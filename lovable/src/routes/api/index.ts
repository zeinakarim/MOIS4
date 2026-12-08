import { createFileRoute } from "@tanstack/react-router";
import { errorFromMessage, handleApi, supabaseRpc, type Rpc } from "@/lib/tables-api";

// Same database switch as src/routes/api/$.ts (secrets TABLES_DB_URL + TABLES_DB_KEY, else Lovable Cloud).
async function makeRpc(): Promise<Rpc> {
  const url = process.env.TABLES_DB_URL;
  const key = process.env.TABLES_DB_KEY;
  if (url && key) return supabaseRpc(url, key);

  const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
  return async (fn, args = {}) => {
    const callRpc = supabaseAdmin.rpc as unknown as (
      fn: string,
      args: Record<string, unknown>,
    ) => Promise<{ data: unknown; error: { message?: string } | null }>;
    const { data, error } = await callRpc(fn, args);
    if (error) throw errorFromMessage(error.message ?? "Database request failed");
    return data;
  };
}

async function handle(request: Request) {
  return handleApi(request, await makeRpc());
}

export const Route = createFileRoute("/api/")({
  server: {
    handlers: {
      GET: async ({ request }) => handle(request),
      POST: async ({ request }) => handle(request),
      OPTIONS: async ({ request }) => handle(request),
    },
  },
});
