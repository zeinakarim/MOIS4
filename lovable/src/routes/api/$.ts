import { createFileRoute } from "@tanstack/react-router";
import { errorFromMessage, handleApi, supabaseRpc, type Rpc } from "@/lib/tables-api";

// Which database does the API talk to?
//  - If the two secrets TABLES_DB_URL and TABLES_DB_KEY are set (Lovable > Settings > Secrets),
//    the API uses that separate Supabase project (the publishable key is enough).
//  - Otherwise it uses the Lovable Cloud database that comes built into this project.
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

export const Route = createFileRoute("/api/$")({
  server: {
    handlers: {
      GET: async ({ request }) => handle(request),
      POST: async ({ request }) => handle(request),
      OPTIONS: async ({ request }) => handle(request),
    },
  },
});
