"use client";

import { BookOpenIcon, BrainIcon, type LucideIcon, PlugIcon, SettingsIcon } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useIsMobile } from "@/hooks/use-mobile";
import { useSettingsSection } from "@/hooks/useSettingsSection";
import { SETTINGS_SECTION_LABELS, SettingsSection } from "@/lib/constants";
import { ConnectorCatalog } from "./ConnectorCatalog";
import { GeneralSettings } from "./GeneralSettings";
import { MemorySettings } from "./MemorySettings";
import { PlaybookSettings } from "./PlaybookSettings";

const SECTION_ICONS: Record<SettingsSection, LucideIcon> = {
  [SettingsSection.General]: SettingsIcon,
  [SettingsSection.Connectors]: PlugIcon,
  [SettingsSection.Playbooks]: BookOpenIcon,
  [SettingsSection.Memory]: BrainIcon,
};

const SECTION_PANELS: Record<SettingsSection, React.ComponentType> = {
  [SettingsSection.General]: GeneralSettings,
  [SettingsSection.Connectors]: ConnectorCatalog,
  [SettingsSection.Playbooks]: PlaybookSettings,
  [SettingsSection.Memory]: MemorySettings,
};

export function SettingsTabs() {
  const [openSection, pickSection] = useSettingsSection();
  const isMobile = useIsMobile();

  return (
    <Tabs
      value={openSection}
      onValueChange={(section) => pickSection(section as SettingsSection)}
      orientation={isMobile ? "horizontal" : "vertical"}
      className="min-h-0 flex-1 gap-0"
    >
      <TabsList
        aria-label="Settings"
        className="max-w-full shrink-0 justify-start overflow-x-auto gap-0.5 rounded-none bg-transparent p-3 group-data-horizontal/tabs:h-auto group-data-vertical/tabs:h-full group-data-vertical/tabs:w-48 group-data-vertical/tabs:border-r"
      >
        {Object.values(SettingsSection).map((section) => {
          const Icon = SECTION_ICONS[section];
          return (
            <TabsTrigger key={section} value={section} className="h-8 flex-none px-2 data-active:bg-muted data-active:shadow-none!">
              <Icon className="max-sm:hidden" />
              {SETTINGS_SECTION_LABELS[section]}
            </TabsTrigger>
          );
        })}
      </TabsList>
      {Object.values(SettingsSection).map((section) => {
        const Panel = SECTION_PANELS[section];
        return (
          <TabsContent key={section} value={section} className="min-h-0 min-w-0 overflow-y-auto">
            <div className="mx-auto w-full max-w-3xl px-4 pt-6 pb-8 sm:px-8 sm:pt-10">
              <Panel />
            </div>
          </TabsContent>
        );
      })}
    </Tabs>
  );
}
