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
        if (!user) return jsonResponse({ error: "Sign in to manage billing." }, 401);

        const admin = createAdminClient();
        const { data: subscription, error } = await admin
            .from("subscriptions")
            .select("stripe_customer_id")
            .eq("user_id", user.id)
            .order("updated_at", { ascending: false })
            .limit(1)
            .maybeSingle();
        if (error) {
            console.error("Unable to find the Stripe customer:", error);
            return jsonResponse({ error: "Billing details could not be loaded. Please try again." }, 500);
        }
        if (!subscription?.stripe_customer_id) {
            return jsonResponse({ error: "No Stripe billing account was found for this school." }, 404);
        }

        const returnUrl = new URL(Deno.env.get("APP_BASE_URL") ?? "");
        const params = new URLSearchParams({
            customer: subscription.stripe_customer_id,
            return_url: returnUrl.toString(),
        });
        const stripeResponse = await fetch("https://api.stripe.com/v1/billing_portal/sessions", {
            method: "POST",
            headers: {
                Authorization: `Bearer ${requiredEnv("STRIPE_SECRET_KEY")}`,
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body: params,
        });
        const stripeResult = await stripeResponse.json();
        if (!stripeResponse.ok || typeof stripeResult.url !== "string") {
            console.error("Stripe could not create a billing portal session:", stripeResult);
            return jsonResponse({ error: "Stripe could not open billing management. Please try again later." }, 502);
        }

        return jsonResponse({ url: stripeResult.url });
    } catch (error) {
        console.error("Unable to create a Stripe billing portal session:", error);
        return jsonResponse({ error: "Billing management could not be opened. Check the payment configuration and try again." }, 500);
    }
});
