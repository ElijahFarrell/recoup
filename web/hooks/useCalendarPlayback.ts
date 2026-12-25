import { useEffect, useRef, useState } from "react";

const MS_PER_DAY = 210;

// Plays day 1 to `lastDay` once, when the calendar scrolls into view. Picking a day stops it.
export function useCalendarPlayback(lastDay: number) {
  const [day, setDay] = useState(1);
  const [isPlaying, setIsPlaying] = useState(false);
  const calendarRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setDay(lastDay);
      return;
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        setIsPlaying(true);
      },
      { threshold: 0.4 },
    );
    if (calendarRef.current) observer.observe(calendarRef.current);
    return () => observer.disconnect();
  }, [lastDay]);

  useEffect(() => {
    if (!isPlaying || day >= lastDay) return;
    const timer = setTimeout(() => setDay(day + 1), MS_PER_DAY);
    return () => clearTimeout(timer);
  }, [isPlaying, day, lastDay]);

  const pickDay = (picked: number) => {
    setIsPlaying(false);
    setDay(picked);
  };
  return { day, pickDay, calendarRef };
}
