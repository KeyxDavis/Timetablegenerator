import { createAdminClient, getAuthenticatedUser, jsonResponse, requiredEnv } from "../_shared/auth.ts";

Deno.serve(async (request) => {
    if (request.method === "OPTIONS") {
        return new Response("ok", { headers: {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
        } });
    }
    if (request.method !== "POST") return jsonResponse({ error: "Method not allowed." }, 405);

    try {
        const user = await getAuthenticatedUser(request);
        if (!user) return jsonResponse({ error: "Sign in to choose a subscription." }, 401);

        let payload: { billing_cycle?: unknown };
        try {
            payload = await request.json();
        } catch {
            return jsonResponse({ error: "A valid JSON request is required." }, 400);
        }
        const cycle = payload.billing_cycle;
        if (cycle !== "monthly" && cycle !== "yearly") {
            return jsonResponse({ error: "Choose a monthly or yearly subscription." }, 400);
        }

        const admin = createAdminClient();
        const [{ data: profile, error: profileError }, { data: access, error: accessError }] = await Promise.all([
            admin.from("profiles").select("id").eq("id", user.id).maybeSingle(),
            admin.from("school_access").select("is_blocked").eq("user_id", user.id).maybeSingle(),
        ]);
        if (profileError || accessError) {
            console.error("Unable to verify school access before checkout:", profileError ?? accessError);
            return jsonResponse({ error: "School access could not be verified. Please try again." }, 500);
        }
        if (!profile) return jsonResponse({ error: "Complete your school profile before subscribing." }, 403);
        if (!access || access.is_blocked) {
            return jsonResponse({ error: "This school cannot start a subscription. Contact the app builder." }, 403);
        }

        const { data: activeSubscriptions, error: subscriptionError } = await admin
            .from("subscriptions")
            .select("stripe_subscription_id")
            .eq("user_id", user.id)
            .eq("status", "active")
            .limit(1);
        if (subscriptionError) {
            console.error("Unable to check the school's subscription:", subscriptionError);
            return jsonResponse({ error: "Subscription status could not be verified. Please try again." }, 500);
        }
        if (activeSubscriptions?.length) {
            return jsonResponse({ error: "This school already has an active subscription. Use Manage billing instead." }, 409);
        }

        const appBaseUrl = new URL(Deno.env.get("APP_BASE_URL") ?? "");
        if (appBaseUrl.protocol !== "https:" && appBaseUrl.hostname !== "localhost" && appBaseUrl.hostname !== "127.0.0.1") {
            return jsonResponse({ error: "APP_BASE_URL must use HTTPS." }, 500);
        }
        const successUrl = new URL(appBaseUrl);
        successUrl.searchParams.set("checkout", "success");
        const cancelUrl = new URL(appBaseUrl);
        cancelUrl.searchParams.set("checkout", "cancelled");

        const params = new URLSearchParams({
            mode: "subscription",
            "line_items[0][price_data][currency]": "usd",
            "line_items[0][price_data][unit_amount]": cycle === "monthly" ? "200" : "2000",
            "line_items[0][price_data][product_data][name]": "School Timetable Generator",
            "line_items[0][price_data][recurring][interval]": cycle === "monthly" ? "month" : "year",
            "line_items[0][quantity]": "1",
            "client_reference_id": user.id,
            "metadata[supabase_user_id]": user.id,
            "subscription_data[metadata][supabase_user_id]": user.id,
            success_url: successUrl.toString(),
            cancel_url: cancelUrl.toString(),
        });
        if (user.email) params.set("customer_email", user.email);

        const stripeResponse = await fetch("https://api.stripe.com/v1/checkout/sessions", {
            method: "POST",
            headers: {
                Authorization: `Bearer ${requiredEnv("STRIPE_SECRET_KEY")}`,
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body: params,
        });
        const stripeResult = await stripeResponse.json();
        if (!stripeResponse.ok || typeof stripeResult.url !== "string") {
            console.error("Stripe could not create checkout:", stripeResult);
            return jsonResponse({ error: "Stripe could not start checkout. Please try again later." }, 502);
        }

        return jsonResponse({ url: stripeResult.url });
    } catch (error) {
        console.error("Unable to create Stripe checkout:", error);
        return jsonResponse({ error: "Checkout could not be started. Check the payment configuration and try again." }, 500);
    }
});
