import { SettingsDialog } from "@/components/SettingsDialog";

// Following a link to Settings inside the app lands here: a pop-up over the page you're on.
// Loading its address directly, like coming back from a sign-in, shows app/settings instead.
export default function SettingsModal() {
  return <SettingsDialog />;
}
