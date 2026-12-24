import { ConnectorCatalog } from "./ConnectorCatalog";
import { PageHeader } from "./PageHeader";

export function ConnectorsScreen() {
  return (
    <>
      <PageHeader title="Connectors" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-4 py-8">
          <ConnectorCatalog heading={<h2 className="text-lg font-medium">Connect apps</h2>} />
        </div>
      </div>
    </>
  );
}
