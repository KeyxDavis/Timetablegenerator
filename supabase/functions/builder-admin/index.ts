import { createAdminClient, getBuilderUser, jsonResponse } from "../_shared/auth.ts";

type SchoolProfile = { id: string; school_name: string; updated_at: string };
type SchoolAccess = { user_id: string; is_blocked: boolean };
type SchoolSubscription = {
    user_id: string;
    billing_cycle: string;
    status: string;
    current_period_end: string | null;
    updated_at: string;
};

Deno.serve(async (request) => {
    if (request.method === "OPTIONS") {
        return new Response("ok", { headers: {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        } });
    }
    if (request.method !== "GET" && request.method !== "POST") {
        return jsonResponse({ error: "Method not allowed." }, 405);
    }

    try {
        const builder = await getBuilderUser(request);
        if (!builder) return jsonResponse({ error: "Builder access is not allowed." }, 403);
        const admin = createAdminClient();

        if (request.method === "GET") {
            const [profilesResult, accessResult, subscriptionsResult] = await Promise.all([
                admin.from("profiles").select("id, school_name, updated_at").order("school_name"),
                admin.from("school_access").select("user_id, is_blocked"),
                admin.from("subscriptions")
                    .select("user_id, billing_cycle, status, current_period_end, updated_at")
                    .order("updated_at", { ascending: false }),
            ]);
            const failure = profilesResult.error ?? accessResult.error ?? subscriptionsResult.error;
            if (failure) {
                console.error("Unable to load builder school records:", failure);
                return jsonResponse({ error: "School records could not be loaded. Please try again." }, 500);
            }

            const accessByUser = new Map<string, boolean>(
                (accessResult.data ?? []).map((row: SchoolAccess): [string, boolean] => [row.user_id, row.is_blocked]),
            );
            const subscriptionsByUser = new Map<string, SchoolSubscription[]>();
            const subscriptionRows: SchoolSubscription[] = subscriptionsResult.data ?? [];
            for (const subscription of subscriptionRows) {
                if (!subscriptionsByUser.has(subscription.user_id)) {
                    subscriptionsByUser.set(subscription.user_id, []);
                }
                subscriptionsByUser.get(subscription.user_id)?.push(subscription);
            }
            return jsonResponse({
                schools: (profilesResult.data ?? []).map((profile: SchoolProfile) => ({
                    ...profile,
                    is_blocked: accessByUser.get(profile.id) ?? false,
                    subscriptions: subscriptionsByUser.get(profile.id) ?? [],
                })),
            });
        }

        let payload: { user_id?: unknown; is_blocked?: unknown };
        try {
            payload = await request.json();
        } catch {
            return jsonResponse({ error: "A valid JSON request is required." }, 400);
        }
        if (typeof payload.user_id !== "string"
            || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(payload.user_id)
            || typeof payload.is_blocked !== "boolean") {
            return jsonResponse({ error: "A school user ID and blocked status are required." }, 400);
        }
        if (payload.user_id === builder.id) {
            return jsonResponse({ error: "You cannot block your own builder account." }, 400);
        }

        const { data: access, error } = await admin
            .from("school_access")
            .update({ is_blocked: payload.is_blocked, updated_at: new Date().toISOString() })
            .eq("user_id", payload.user_id)
            .select("user_id, is_blocked")
            .maybeSingle();
        if (error) {
            console.error("Unable to update school access:", error);
            return jsonResponse({ error: "School access could not be updated. Please try again." }, 500);
        }
        if (!access) return jsonResponse({ error: "School not found." }, 404);
        return jsonResponse({ school: access });
    } catch (error) {
        console.error("Builder dashboard request failed:", error);
        return jsonResponse({ error: "The builder dashboard could not complete this request." }, 500);
    }
});
