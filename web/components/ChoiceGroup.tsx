import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

type ChoiceGroupProps<Choice extends string> = {
  label: string;
  choices: Choice[];
  names: Record<Choice, string>;
  picked: Choice;
  onPick: (choice: Choice) => void;
};

export function ChoiceGroup<Choice extends string>({ label, choices, names, picked, onPick }: ChoiceGroupProps<Choice>) {
  return (
    <ToggleGroup
      aria-label={label}
      variant="outline"
      size="sm"
      spacing={0}
      className="shrink-0"
      value={[picked]}
      // Pressing the choice that's already on leaves nothing picked, which changes nothing.
      onValueChange={([choice]) => choice && onPick(choice as Choice)}
    >
      {choices.map((choice) => (
        <ToggleGroupItem key={choice} value={choice} className="px-3">
          {names[choice]}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
