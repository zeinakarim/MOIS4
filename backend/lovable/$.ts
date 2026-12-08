import { createFileRoute } from "@tanstack/react-router";
import { errorFromMessage, handleApi, supabaseRpc, type Rpc } from "@/lib/tables-api";

// Database used by the API: a separate Supabase project (publishable key; safe to be public because the
// tables are closed and only the api_* functions can be called). Set the secret TABLES_DB_URL to "builtin"
// to go back to this project's built-in database.
const DEFAULT_DB_URL = "https://tafvqubgatxtcpolgshx.supabase.co";
const DEFAULT_DB_KEY = "sb_publishable_1TMOCDBNsOGa1klwUah6zA_dsNHmKkW";

async function makeRpc(): Promise<Rpc> {
  const url = process.env["TABLES_DB_URL"] || DEFAULT_DB_URL;
  if (url !== "builtin") return supabaseRpc(url, process.env["TABLES_DB_KEY"] || DEFAULT_DB_KEY);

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

export const Route = createFileRoute("/api/$")({
  server: {
    handlers: {
      GET: async ({ request }) => handle(request),
      POST: async ({ request }) => handle(request),
      OPTIONS: async ({ request }) => handle(request),
    },
  },
});
