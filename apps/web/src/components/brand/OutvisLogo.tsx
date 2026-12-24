import type { SVGProps } from "react";

export const OUTVIS_BRAND = {
  name: "Outvis",
  tagline: "See Beyond the Tape",
  subtitle: "Autonomous AI Research · Indian Markets",
} as const;

interface OutvisIconProps extends SVGProps<SVGSVGElement> {
  size?: number;
}

/**
 * Official Outvis diagonal-sightline "O" mark.
 * Uses `currentColor` by default so it adapts to light, dark, and obsidian surfaces.
 */
export function OutvisIcon({ size = 24, className, ...props }: OutvisIconProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 80 80"
      width={size}
      height={size}
      role="img"
      aria-label="Outvis icon"
      className={className}
      {...props}
    >
      <path
        fill="currentColor"
        transform="translate(11,-47)"
        d="M30 53C49.9 53 64 67.7 64 86.7C64 106.1 50 120 30 120C21.3 120 12.9 117.2 6.4 112.2L21.4 103.9C35.5 101.7 44.8 94.7 46.2 82.9C46.8 77.3 45.8 71.9 43 67.2C26.3 74.5 10.6 88.3-1.2 104.5C-5 99-6.3 93-6.3 86.7C-6.3 67.7 9.3 53 30 53Z"
      />
    </svg>
  );
}

interface OutvisWordmarkProps extends SVGProps<SVGSVGElement> {
  height?: number;
}

/**
 * Official Outvis wordmark SVG with signature diagonal-cut "O" and split "V".
 * Uses `currentColor` so it renders crisply on both light and dark backgrounds.
 */
export function OutvisWordmark({
  height = 26,
  className,
  ...props
}: OutvisWordmarkProps) {
  const width = Math.round((332 / 100) * height);
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 332 100"
      width={width}
      height={height}
      role="img"
      aria-label="Outvis"
      className={className}
      {...props}
    >
      <g fill="currentColor" transform="translate(7,-24)">
        <path
          fillRule="evenodd"
          d="M30 53C49.9 53 64 67.7 64 86.7C64 106.1 50 120 30 120C21.3 120 12.9 117.2 6.4 112.2L21.4 103.9C35.5 101.7 44.8 94.7 46.2 82.9C46.8 77.3 45.8 71.9 43 67.2C26.3 74.5 10.6 88.3-1.2 104.5C-5 99-6.3 93-6.3 86.7C-6.3 67.7 9.3 53 30 53Z"
        />
        <path d="M69 55H88V87.4C88 96.6 91.4 103.4 99.5 103.4C107.3 103.4 111 96.5 111 87.4V55H129.3V88.8C129.3 108.2 118.8 120.2 99.1 120.2C79.7 120.2 69 108.2 69 88.8Z" />
        <path d="M134.8 47.5L153.6 40.1V55H170V70.8H153.6V91.3C153.6 99 157.4 103.1 163.2 103.1C165.5 103.1 168 102.8 170.1 101.8V117.8C166.8 119.2 162.8 119.6 158.6 119.6C142.3 119.6 134.8 109.4 134.8 92.8Z" />
        <path d="M169.8 55H190.7L203.5 83.2L187.2 101.1Z" />
        <path d="M214.6 55H236.3L227.8 76.7L205.3 94.5Z" />
        <path d="M192.9 106L222.2 87L212.2 118.8H197.8Z" />
        <path d="M240.5 55H259V118.8H240.5Z" />
        <circle cx="249.8" cy="38.2" r="10.5" />
        <path d="M288.7 53.1C301 53.1 311.1 57.5 318.6 63.2L309.4 75.8C303.3 71.2 296.5 68.3 289.2 68.3C284 68.3 280.9 70.2 280.9 73.7C280.9 77.5 286.2 78.7 294.6 81C309.6 85 320.5 89.2 320.5 101.1C320.5 113 309.7 120.5 292.9 120.5C279.8 120.5 268.5 116.2 262.9 109.8L272.3 96.6C278.8 102.3 285.5 105.4 293.3 105.4C299.2 105.4 302.8 103.4 302.8 100C302.8 95.7 296.5 94.9 287.8 92.5C273.3 88.6 264.1 83.2 264.1 72.5C264.1 60.8 273.9 53.1 288.7 53.1Z" />
      </g>
    </svg>
  );
}
