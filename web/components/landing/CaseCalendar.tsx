"use client";

import { useCalendarPlayback } from "@/hooks/useCalendarPlayback";
import { CALENDAR_DAYS, CALENDAR_EVENTS, Party, REFUND_DAY } from "@/lib/landing";
import { cn } from "@/lib/utils";

const PARTY_STYLES: Record<Party, string> = {
  [Party.You]: "bg-stamp text-white",
  [Party.Recoup]: "bg-carbon text-white",
  [Party.Them]: "bg-carbon-pale",
  [Party.Refund]: "bg-ink text-white",
};

const LEGEND = [
  { label: "You", swatch: "bg-stamp" },
  { label: "Recoup", swatch: "bg-carbon" },
  { label: "Them", swatch: "bg-carbon-pale ring-1 ring-carbon/30" },
];

const DAYS = Array.from({ length: CALENDAR_DAYS }, (_, index) => index + 1);

export function CaseCalendar() {
  const { day, pickDay, calendarRef } = useCalendarPlayback(REFUND_DAY);
  return (
    <>
      <div ref={calendarRef} className="mt-11 grid grid-cols-7 border-t border-l border-ink/15">
        {DAYS.map((calendarDay) => (
          <CalendarDay key={calendarDay} calendarDay={calendarDay} isReached={calendarDay <= day} isToday={calendarDay === day} />
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-x-7 gap-y-3 pt-4">
        <span className="min-w-16 font-bold tabular-nums">Day {day}</span>
        <input
          type="range"
          aria-label="Day of the case"
          min={1}
          max={CALENDAR_DAYS}
          value={day}
          onChange={(event) => pickDay(event.target.valueAsNumber)}
          className="h-7 min-w-52 flex-1 cursor-pointer accent-carbon"
        />
        {LEGEND.map(({ label, swatch }) => (
          <span key={label} className="flex items-center gap-2">
            <span className={cn("size-3 rounded-[3px]", swatch)} />
            {label}
          </span>
        ))}
      </div>
    </>
  );
}

type CalendarDayProps = { calendarDay: number; isReached: boolean; isToday: boolean };

function CalendarDay({ calendarDay, isReached, isToday }: CalendarDayProps) {
  const event = CALENDAR_EVENTS[calendarDay];
  return (
    <div
      className={cn(
        "min-h-20 border-r border-b border-ink/15 p-1.5 text-[0.65rem] leading-tight font-semibold hyphens-auto transition-colors duration-200 sm:min-h-28 sm:px-3 sm:py-2.5 sm:text-[0.95rem]",
        isReached && event && PARTY_STYLES[event.party],
        isToday && "ring-3 ring-ink ring-inset",
      )}
    >
      <span className="mb-0.5 block font-normal opacity-70 sm:mb-1.5">{calendarDay}</span>
      {event && <span className={cn("transition-opacity duration-200", !isReached && "opacity-0")}>{event.text}</span>}
    </div>
  );
}
