import { CalendarIcon, HardDriveIcon, type LucideIcon, MailIcon } from "lucide-react";
import { ConnectorName } from "./constants";

export const CONNECTOR_ICONS: Record<ConnectorName, LucideIcon> = {
  [ConnectorName.Gmail]: MailIcon,
  [ConnectorName.Outlook]: MailIcon,
  [ConnectorName.GoogleDrive]: HardDriveIcon,
  [ConnectorName.GoogleCalendar]: CalendarIcon,
};
