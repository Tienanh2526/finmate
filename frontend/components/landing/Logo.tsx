interface LogoProps {
  size?: number;
  withWordmark?: boolean;
  wordmarkClassName?: string;
}

// Real brand mark (frontend/public/logo.png) — same asset used for the site favicon
// in app/layout.tsx. The source PNG has no alpha channel and solid-black pixels
// outside its own rounded-square artwork, so it's scaled up and clipped by an
// overflow-hidden rounded container to crop that black fringe out.
export function Logo({ size = 40, withWordmark = true, wordmarkClassName = "" }: LogoProps) {
  return (
    <div className="flex items-center gap-2.5">
      <div
        className="overflow-hidden rounded-xl"
        style={{ width: size, height: size }}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/logo.png"
          alt="Finmate"
          className="h-full w-full scale-[1.16] object-cover"
        />
      </div>
      {withWordmark && (
        <span className={`font-landing-heading font-bold ${wordmarkClassName}`}>Finmate</span>
      )}
    </div>
  );
}
