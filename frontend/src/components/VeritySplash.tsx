"use client";

interface Props {
  exiting: boolean;
}

export function VeritySplash({ exiting }: Props) {
  return (
    <div
      aria-label="Loading verity"
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center bg-canvas px-6 transition-all duration-500 ease-spring ${
        exiting
          ? "opacity-0 scale-[0.985] pointer-events-none"
          : "opacity-100 scale-100"
      }`}
    >
      <div className="relative flex flex-col items-center select-none">
        {/* Lowercase "verity" with smooth handwritten left-to-right ink reveal */}
        <div className="verity-ink-reveal inline-flex items-baseline leading-none text-ink">
          <span className="font-editorial italic font-normal text-[64px] sm:text-[74px] tracking-[-0.02em] pr-[1px]">
            ve
          </span>
          <span className="font-display font-semibold text-[50px] sm:text-[58px] tracking-[-0.045em]">
            rity
          </span>
        </div>

        {/* Fountain-pen calligraphic underline sweep */}
        <svg
          viewBox="0 0 220 22"
          fill="none"
          aria-hidden="true"
          className="w-[170px] sm:w-[200px] h-5 -mt-1.5 overflow-visible"
        >
          <path
            d="M 8 15 C 48 19, 108 4, 158 12 C 182 16, 198 12, 212 8"
            stroke="rgb(var(--v-sage))"
            strokeWidth="1.75"
            strokeLinecap="round"
            className="verity-pen-stroke"
          />
          <circle
            cx="213"
            cy="7.5"
            r="2"
            fill="rgb(var(--v-terracotta))"
            className="verity-ink-dot"
          />
        </svg>
      </div>
    </div>
  );
}
