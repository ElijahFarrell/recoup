import { useState } from "react";
import type { Connector } from "@/lib/api";
import { CONNECTOR_CATEGORIES, CONNECTOR_CATEGORY_LABELS, CONNECTOR_LABELS, ConnectorCategory, ConnectorFilter } from "@/lib/constants";
import { useConnectors } from "./useConnectors";

function matchesSearch({ name }: Connector, searchText: string) {
  const label = CONNECTOR_LABELS[name];
  const searchable = `${label.name} ${label.use} ${CONNECTOR_CATEGORY_LABELS[CONNECTOR_CATEGORIES[name]]}`;
  return searchable.toLowerCase().includes(searchText.trim().toLowerCase());
}

function matchesFilter({ name, connected }: Connector, filter: ConnectorFilter) {
  if (filter === ConnectorFilter.All) return true;
  if (filter === ConnectorFilter.Connected) return connected;
  return CONNECTOR_CATEGORIES[name] === filter;
}

// The apps to show for what's typed and picked, grouped by category.
export function useConnectorCatalog() {
  const { connectors, isAvailable, hasGmail, isLoading, isError } = useConnectors();
  const [searchText, setSearchText] = useState("");
  const [filter, setFilter] = useState<ConnectorFilter>(ConnectorFilter.All);

  const shown = connectors.filter((connector) => matchesFilter(connector, filter) && matchesSearch(connector, searchText));
  const sections = Object.values(ConnectorCategory)
    .map((category) => ({ category, connectors: shown.filter(({ name }) => CONNECTOR_CATEGORIES[name] === category) }))
    .filter((section) => section.connectors.length > 0);

  return {
    sections,
    connected: connectors.filter((connector) => connector.connected),
    searchText,
    // Searching looks through every app, whichever filter was on.
    search: (text: string) => {
      setSearchText(text);
      setFilter(ConnectorFilter.All);
    },
    filter,
    pickFilter: (picked: ConnectorFilter) => {
      setFilter(picked);
      setSearchText("");
    },
    isShowingEverything: filter === ConnectorFilter.All && searchText.trim() === "",
    isAvailable,
    hasGmail,
    isLoading,
    isError,
  };
}
