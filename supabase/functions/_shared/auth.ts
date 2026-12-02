import { createClient, type User } from "https://esm.sh/@supabase/supabase-js@2";

export const corsHeaders = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};

export function jsonResponse(body: unknown, status = 200): Response {
    return new Response(JSON.stringify(body), {
        status,
        headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
}

export function createAdminClient() {
    return createClient(
        requiredEnv("SUPABASE_URL"),
        requiredEnv("SUPABASE_SERVICE_ROLE_KEY"),
        { auth: { autoRefreshToken: false, persistSession: false } },
    );
}

export async function getAuthenticatedUser(request: Request): Promise<User | null> {
    const authorization = request.headers.get("Authorization");
    const token = authorization?.match(/^Bearer\s+(.+)$/i)?.[1];
    if (!token) return null;

    const client = createClient(
        requiredEnv("SUPABASE_URL"),
        requiredEnv("SUPABASE_ANON_KEY"),
        { auth: { autoRefreshToken: false, persistSession: false } },
    );
    const { data, error } = await client.auth.getUser(token);
    if (error) {
        console.error("Unable to verify the Supabase access token:", error.message);
        return null;
    }
    return data.user;
}

export async function getBuilderUser(request: Request): Promise<User | null> {
    const user = await getAuthenticatedUser(request);
    const allowedEmail = requiredEnv("BUILDER_ADMIN_EMAIL").trim().toLowerCase();
    return user?.email?.toLowerCase() === allowedEmail ? user : null;
}

export function requiredEnv(name: string): string {
    const value = Deno.env.get(name);
    if (!value) throw new Error(`Missing required environment variable: ${name}`);
    return value;
}
