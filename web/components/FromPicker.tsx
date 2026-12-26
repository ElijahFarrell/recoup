import { ChevronDownIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

type FromPickerProps = { address: string; options: string[]; onPick: (address: string) => void };

// Which of your accounts an email goes out from.
export function FromPicker({ address, options, onPick }: FromPickerProps) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" className="-mx-1.5 h-auto max-w-full gap-1 px-1.5 py-0 font-normal" aria-label={`Send from ${address}`} />}
      >
        <span className="truncate">{address}</span>
        <ChevronDownIcon className="text-muted-foreground" />
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-auto max-w-80">
        <DropdownMenuRadioGroup value={address} onValueChange={(picked) => onPick(picked as string)}>
          {options.map((option) => (
            <DropdownMenuRadioItem key={option} value={option} closeOnClick>
              <span className="truncate">{option}</span>
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
