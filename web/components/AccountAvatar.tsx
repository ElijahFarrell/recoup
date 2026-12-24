import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import type { Account } from "@/lib/api";

type AccountAvatarProps = { account: Account; size?: React.ComponentProps<typeof Avatar>["size"] };

export function AccountAvatar({ account, size }: AccountAvatarProps) {
  return (
    <Avatar size={size} aria-hidden>
      <AvatarFallback className="uppercase">{(account.name || account.email).charAt(0)}</AvatarFallback>
    </Avatar>
  );
}
