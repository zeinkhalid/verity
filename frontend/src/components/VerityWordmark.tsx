"use client";

interface Props {
  size?: "sm" | "md" | "lg";
}

export function VerityWordmark({ size = "md" }: Props) {
  const sizes = {
    sm: { serif: "text-[22px]", sans: "text-[17px]" },
    md: { serif: "text-[26px]", sans: "text-[20px]" },
    lg: { serif: "text-[40px]", sans: "text-[31px]" },
  }[size];

  return (
    <span
      className="inline-flex items-baseline select-none leading-none text-ink"
      aria-label="verity"
    >
      <span
        className={`font-editorial italic font-normal tracking-[-0.02em] pr-[0.5px] ${sizes.serif}`}
      >
        ve
      </span>
      <span
        className={`font-display font-semibold tracking-[-0.045em] ${sizes.sans}`}
      >
        rity
      </span>
    </span>
  );
}
