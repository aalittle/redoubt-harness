/* The program that macOS starts. It runs the Python inside the app with main.py, and nothing that
   the person's own Mac has. Paths are worked out from where the app is, so it can be moved. */
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv) {
  char raw[PATH_MAX], here[PATH_MAX], python[PATH_MAX], script[PATH_MAX];
  uint32_t size = sizeof raw;
  if (_NSGetExecutablePath(raw, &size) != 0 || realpath(raw, here) == NULL) return 71;
  char *contents = dirname(dirname(here));
  if (snprintf(python, sizeof python, "%s/Resources/python/bin/python3.12", contents) >= PATH_MAX ||
      snprintf(script, sizeof script, "%s/Resources/main.py", contents) >= PATH_MAX)
    return 71;
  char **args = calloc((size_t)argc + 5, sizeof *args);
  if (args == NULL) return 71;
  int n = 0;
  args[n++] = python;
  args[n++] = "-I"; /* no PYTHON* settings, and no packages of the person's own */
  args[n++] = "-B"; /* writing a .pyc into the app would break its signature */
  args[n++] = script;
  for (int i = 1; i < argc; i++) args[n++] = argv[i];
  execv(python, args);
  perror("Redoubt");
  return 71;
}
