import { ConnectorsDialog } from "@/components/ConnectorsDialog";

// Following a link to /connectors inside the app lands here: a pop-up over the page you're on.
// Loading /connectors directly, like coming back from a sign-in, shows app/connectors instead.
export default function ConnectorsModal() {
  return <ConnectorsDialog />;
}
