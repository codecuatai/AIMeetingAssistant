/** Biểu tượng nhận diện dạng dải sóng âm kết hợp dòng biên bản. */
export function BrandMark({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 28 28"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <rect width="28" height="28" rx="6" fill="var(--accent-primary)" />
      <path
        d="M6.5 14V11M10 18.5V9.5M13.5 21V7M17 16.5V11.5M20.5 14.5V13.5"
        stroke="var(--ink-inverse)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <circle cx="20.5" cy="8.5" r="2" fill="var(--accent-signal)" />
    </svg>
  );
}
