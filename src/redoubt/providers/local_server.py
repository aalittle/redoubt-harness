"""A model that another program on this computer serves, such as LM Studio or llama.cpp's server.

The program must speak the OpenAI-style chat API. Redoubt only ever connects to 127.0.0.1: the
person chooses a port and a model, never an address. The program itself could pass a request on, so
a model that is known to run in a cloud is refused before it is sent anything. See ADR 0041 and
ADR 0108.
"""

import argparse
import json
import re
import socket
import time
from collections.abc import Callable
from typing import Annotated, Any
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from redoubt.injection import strip_controls
from redoubt.messages import (
    AssistantMessage,
    FunctionCall,
    Message,
    TextContent,
    ToolCall,
    ToolMessage,
)
from redoubt.providers.base import (
    BY_ANOTHER_PROGRAM,
    ChatRequest,
    ChatResponse,
    CloudRefused,
    ModelOutputError,
    ProviderError,
    Route,
    Usage,
)

HOST = "127.0.0.1"
DEFAULT_PORT = 1234  # LM Studio's
MAX_REPLY_BYTES = 1_000_000
MAX_FACTS_BYTES = 20_000_000  # what a program says of a model can hold its licence and every layer
FACTS_TIMEOUT = 10.0
CONNECT_TIMEOUT = 0.5  # to a port on this computer, which takes about a millisecond
DEFAULT_TIMEOUT = 60.0
# A model may think before it answers, and those tokens count too. The run's time still limits it.
ROOM_TO_THINK = 4096
MODEL_NAME = re.compile(r"[\w.@:/-]{1,120}", re.ASCII)

_THOUGHT_ENDS = ("<|END_THINKING|>", "</think>")
_THOUGHT_STARTS = ("<|START_THINKING|>", "<think>")
# What a server may leave around the answer when it doesn't know the model's own format.
_WRAPPING = re.compile(r"<\|(?:START|END)_(?:TEXT|RESPONSE)\|>|<\|END_OF_TURN_TOKEN\|>")


class _Reply(BaseModel):
    """Servers differ in what else they send, so these ignore the unknown."""

    model_config = ConfigDict(extra="ignore")


class _Function(_Reply):
    name: str
    arguments: str


class _Call(_Reply):
    function: _Function


class _Said(_Reply):
    content: str | None = None
    tool_calls: list[_Call] | None = None


class _Choice(_Reply):
    message: _Said
    finish_reason: str | None = None


_Count = Annotated[int, Field(ge=0, le=10_000_000)]


class _Usage(_Reply):
    prompt_tokens: _Count
    completion_tokens: _Count


class _Body(_Reply):
    model: str | None = None
    choices: list[_Choice] = Field(min_length=1)
    usage: _Usage


class _Listed(_Reply):
    id: str


class _List(_Reply):
    data: list[_Listed]


def named_as_cloud(model: str) -> bool:
    """Ollama's own names for a model that runs on its servers: `x:cloud` and `x:120b-cloud`. The
    same rule as its `modelref.go`, and a name with no colon that ends so is refused as well."""
    last = model.lower().rpartition(":")[2]
    return last == "cloud" or last.endswith("-cloud")


class LocalServerProvider:
    """A `ModelProvider` for the local route. One request for each call: no retries."""

    route: Route = "local"

    def __init__(
        self,
        model: str,
        port: int = DEFAULT_PORT,
        *,
        transport: httpx.BaseTransport | None = None,  # tests pass one that never connects
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.name = f"{BY_ANOTHER_PROGRAM}{model}"
        self.about = (
            f"{model}, run by another program on port {port} of this computer. Redoubt can't see"
            " what that program does with what it is given"
        )
        self.fix = "Start that program and its server, or run “redoubt model reset” in a terminal."
        self._model = model
        self._base = f"http://{HOST}:{port}"
        self._port = port
        self._transport = transport
        self._clock = clock

    def chat(self, request: ChatRequest) -> ChatResponse:
        started = self._clock()
        timeout = DEFAULT_TIMEOUT if request.timeout_seconds is None else request.timeout_seconds
        if timeout <= 0:
            raise ProviderError("there is no time left to ask the model")
        self.refuse_a_cloud_model(min(timeout, FACTS_TIMEOUT))
        self.check_it_is_offered(min(timeout, FACTS_TIMEOUT))
        timeout -= self._clock() - started
        if timeout <= 0:
            raise ProviderError("there is no time left to ask the model")
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [_plain(message) for message in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens + ROOM_TO_THINK,
            "stream": False,
        }
        if request.tools:
            body["tools"] = [tool.model_dump() for tool in request.tools]
        if request.seed is not None:
            body["seed"] = request.seed
        status, raw = self._send(
            "POST", "/v1/chat/completions", json.dumps(body).encode(), timeout, MAX_REPLY_BYTES
        )
        if status != 200:
            raise ProviderError(
                f"the model server refused the request (HTTP {status})."
                f" Is a model named {self._model} loaded there?"
            )
        latency_ms = int((self._clock() - started) * 1000)
        try:
            reply = _Body.model_validate_json(raw)
        except ValidationError:  # its text would quote the reply
            raise ProviderError("the model server's reply is not in the expected form") from None
        used = Usage(tokens_in=reply.usage.prompt_tokens, tokens_out=reply.usage.completion_tokens)
        if reply.model != self._model:
            # Some servers answer with whatever they have loaded. An answer must not go under the
            # wrong name. A server that repeats the name it was given can't be caught this way.
            other = strip_controls(reply.model or "one without a name")[:120]
            wrong = ProviderError(f"asked for the model {self._model}, and {other} answered")
            wrong.usage = used
            raise wrong
        said = reply.choices[0].message
        try:
            if reply.choices[0].finish_reason == "length":
                raise ModelOutputError("truncated", "the reply was cut off", said.content or "")
            message = _message(said)
        except ModelOutputError as error:
            error.usage = used
            raise
        return ChatResponse(message=message, usage=used, latency_ms=latency_ms, raw=said.content)

    def refuse_a_cloud_model(self, timeout: float = FACTS_TIMEOUT) -> None:
        """Raise if the program would pass a request on to another computer, as far as it says.

        Ollama serves cloud models at the same address as local ones, and lets a person give one any
        name. So the name is not enough, and it is asked before each request: the name can come to
        mean another model at any time. It gets the model's name and nothing else. Programs that
        don't know the question answer with an error, and that says nothing against the model.
        """
        if named_as_cloud(self._model):
            raise CloudRefused(f"{self._model} is a cloud model, and Redoubt sends nothing to one")
        asked = json.dumps({"model": self._model}).encode()
        status, raw = self._send("POST", "/api/show", asked, timeout, MAX_FACTS_BYTES)
        if status == 403:  # Ollama, with its cloud turned off, on a name for a cloud model
            raise CloudRefused(f"the program that runs {self._model} may not say where it runs")
        if status >= 500 and status != 501:  # 501: it takes no such request
            raise ProviderError(
                f"the model server could not say where {self._model} runs (HTTP {status})"
            )
        if status != 200:
            return
        try:
            facts = json.loads(raw)
        except (ValueError, RecursionError):
            return  # not Ollama, which answers with JSON
        if isinstance(facts, dict) and ({"remote_host", "remote_model"} & set(facts)):  # pyright: ignore[reportUnknownArgumentType]
            raise CloudRefused(
                f"{self._model} runs on another computer, and Redoubt sends nothing to one"
            )

    def check_it_is_offered(self, timeout: float) -> None:
        """Raise if the program no longer has this model. It may have been started again with
        another one, or be another program by now, and many answer to any name they are given."""
        offered = self.models(timeout)
        if self._model not in offered and f"{self._model}:latest" not in offered:
            raise ProviderError(
                f"the program on port {self._port} does not offer a model named {self._model}"
            )

    def models(self, timeout: float = FACTS_TIMEOUT) -> list[str]:
        """The names of the models that the program offers, as it writes them."""
        status, raw = self._send("GET", "/v1/models", None, timeout, MAX_REPLY_BYTES)
        try:
            if status != 200:
                raise ValueError
            listed = _List.model_validate_json(raw)
        except ValueError:
            raise ProviderError(
                f"the program on port {self._port} does not list its models, so it may be"
                " something else"
            ) from None
        return [item.id for item in listed.data if MODEL_NAME.fullmatch(item.id)]

    def missing(self) -> str | None:
        """Only whether something listens there: a program that is busy answers nothing else."""
        if named_as_cloud(self._model):
            return "a cloud model was chosen, and Redoubt sends nothing to one"
        try:
            socket.create_connection((HOST, self._port), CONNECT_TIMEOUT).close()
        except OSError:
            return f"the program that runs {self._model} does not answer on port {self._port}"
        return None

    def loaded(self) -> bool:
        return True  # the program loads it, and doesn't say how far it is

    def close(self) -> None:
        """Its memory is the other program's."""

    def _send(
        self, method: str, path: str, content: bytes | None, timeout: float, most: int
    ) -> tuple[int, bytes]:
        """The status and the reply. A reply other than 200 is not read."""
        # trust_env=False: a proxy named in the environment gets no say in where this goes, and
        # httpx follows no redirect unless told to. So nothing goes to another computer from here.
        started = self._clock()
        client = httpx.Client(transport=self._transport, timeout=timeout, trust_env=False)
        headers = {"Content-Type": "application/json"}
        url = self._base + path
        try:
            with client, client.stream(method, url, content=content, headers=headers) as response:
                if response.status_code != 200:
                    return response.status_code, b""
                received = bytearray()
                for chunk in response.iter_bytes():
                    received += chunk
                    if len(received) > most:
                        raise ProviderError("the model server's reply is too large")
                    if self._clock() - started > timeout:
                        raise ProviderError(f"the model ran past the {timeout:.0f} s time limit")
                return 200, bytes(received)
        except httpx.ConnectError:
            raise ProviderError(
                f"no model server answers on port {self._port} of this computer"
            ) from None
        except httpx.TimeoutException:
            raise ProviderError(f"the model ran past the {timeout:.0f} s time limit") from None
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
            # Only its type: the message could quote the request.
            raise ProviderError(
                f"the request to the model server failed: {type(error).__name__}"
            ) from None


def _plain(message: Message) -> dict[str, Any]:
    """A message in the form these servers take, which has no documents and no tool plan."""
    if isinstance(message, ToolMessage):
        data = [item.document.data for item in message.content]
        return {
            "role": "tool",
            "tool_call_id": message.tool_call_id,
            "content": json.dumps(data[0] if len(data) == 1 else data, ensure_ascii=False),
        }
    if isinstance(message, AssistantMessage):
        text = "".join(part.text for part in message.content or []) or message.tool_plan or ""
        plain: dict[str, Any] = {"role": "assistant", "content": text}
        if message.tool_calls:
            plain["tool_calls"] = [call.model_dump() for call in message.tool_calls]
        return plain
    return message.model_dump()


def _message(said: _Said) -> AssistantMessage:
    text = said.content or ""
    for end in _THOUGHT_ENDS:
        text = text.rpartition(end)[2]
    if text.lstrip().startswith(_THOUGHT_STARTS):
        raise ModelOutputError("truncated", "the reply stopped while thinking", said.content or "")
    text = _WRAPPING.sub("", text).strip()
    if "<|" in text:
        raise ModelOutputError("bad_structure", "a control token in the answer", said.content or "")
    if not text and not said.tool_calls:
        raise ModelOutputError("empty_response", "the reply has no answer", said.content or "")
    prefix = f"call_{uuid4().hex[:12]}"  # our own ids, as for the other models
    calls = [
        ToolCall(
            id=f"{prefix}_{number}",
            function=FunctionCall(name=call.function.name, arguments=call.function.arguments),
        )
        for number, call in enumerate(said.tool_calls or [])
    ]
    if calls:
        return AssistantMessage(tool_plan=text or None, tool_calls=calls)
    return AssistantMessage(content=[TextContent(text=text)])


def model_name(text: str) -> str:
    if MODEL_NAME.fullmatch(text) is None:
        raise argparse.ArgumentTypeError("letters, digits and . _ - @ : / only")
    if named_as_cloud(text):
        raise argparse.ArgumentTypeError("that is a cloud model, and Redoubt sends nothing to one")
    return text


def port_number(text: str) -> int:
    if not text.isascii() or not text.isdigit() or not 1 <= int(text[:6]) <= 65535:
        raise argparse.ArgumentTypeError("a number from 1 to 65535")
    return int(text)


def add_server_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--server-model",
        type=model_name,
        metavar="NAME",
        help="use this model from a server on this computer, such as LM Studio, this once",
    )
    parser.add_argument(
        "--server-port",
        type=port_number,
        default=DEFAULT_PORT,
        metavar="PORT",
        help=f"where that server listens on {HOST} (default {DEFAULT_PORT})",
    )
