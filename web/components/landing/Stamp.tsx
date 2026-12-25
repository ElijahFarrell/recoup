export function Stamp({ children }: { children: React.ReactNode }) {
  return (
    <span className="poster-type inline-block font-poster -rotate-5 rounded-md border-4 border-stamp px-3.5 text-3xl leading-snug text-stamp">{children}</span>
  );
}
