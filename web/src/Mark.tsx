/** The logo, at its small size: a star fort at an angle, with a building in its yard. The name
    stands beside it. The walls take the color of the words, so they show in forced colors too. */
export function Mark() {
  return (
    <svg className="fort" viewBox="0 0 96 96" aria-hidden="true">
      <path className="left" d="M1 42.5L28.9 58.9L48 82.9L48 95.9L28.9 71.9L1 55.5z" />
      <path className="right" d="M48 82.9L67.1 58.9L95 42.5L95 55.5L67.1 71.9L48 95.9z" />
      <path
        fillRule="evenodd"
        d="M48 2.1L67.1 26.1L95 42.5L67.1 58.9L48 82.9L28.9 58.9L1 42.5L28.9 26.1zM48 16.5L60.3 32L78.2 42.5L60.3 53L48 68.5L35.7 53L17.8 42.5L35.7 32z"
      />
      <path className="house" d="M35 42.5L40 31.5h16l5 11h-2.5V53h-21V42.5z" />
    </svg>
  );
}
