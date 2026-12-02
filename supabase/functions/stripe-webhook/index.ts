import { createAdminClient, jsonResponse, requiredEnv } from "../_shared/auth.ts";

function bytesToHex(bytes: Uint8Array): string {
    return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function constantTimeEqual(left: string, right: string): boolean {
    if (left.length !== right.length) return false;
    let difference = 0;
    for (let index = 0; index < left.length; index += 1) {
        difference |= left.charCodeAt(index) ^ right.charCodeAt(index);
    }
    return difference === 0;
}

async function verifyStripeSignature(body: string, header: string | null, secret: string): Promise<boolean> {
    if (!header) return false;
    const parts = header.split(",").map((part) => part.trim().split("=", 2));
    const timestamp = parts.find(([key]) => key === "t")?.[1];
    const signatures = parts.filter(([key]) => key === "v1").map(([, value]) => value);
    if (!timestamp || !/^\d+$/.test(timestamp) || signatures.length === 0) return false;
    if (Math.abs(Date.now() / 1000 - Number(timestamp)) > 300) return false;

    const key = await crypto.subtle.importKey(
        "raw",
        new TextEncoder().encode(secret),
        { name: "HMAC", hash: "SHA-256" },
        false,
        ["sign"],
    );
    const signed = await crypto.subtle.sign(
        "HMAC",
        key,
        new TextEncoder().encode(`${timestamp}.${body}`),
    );
    const expected = bytesToHex(new Uint8Array(signed));
    return signatures.some((signature) => constantTimeEqual(signature, expected));
}

async function retrieveStripeSubscription(subscriptionId: string) {
    const response = await fetch(`https://api.stripe.com/v1/subscriptions/${encodeURIComponent(subscriptionId)}`, {
        headers: { Authorization: `Bearer ${requiredEnv("STRIPE_SECRET_KEY")}` },
    });
    const subscription = await response.json();
    if (!response.ok) {
        console.error("Unable to retrieve Stripe subscription:", subscription);
        throw new Error("Stripe subscription lookup failed.");
    }
    return subscription;
}

async function saveSubscription(subscription: Record<string, unknown>, userIdOverride?: string) {
    const metadata = subscription.metadata as Record<string, string> | undefined;
    const userId = userIdOverride ?? metadata?.supabase_user_id;
    const customerId = typeof subscription.customer === "string" ? subscription.customer : null;
    const id = typeof subscription.id === "string" ? subscription.id : null;
    const recurring = ((subscription.items as { data?: Array<{ price?: { recurring?: { interval?: string } } }> } | undefined)
        ?.data?.[0]?.price?.recurring?.interval);
    if (!userId || !customerId || !id || (recurring !== "month" && recurring !== "year")) {
        throw new Error("Stripe subscription is missing its school, customer, or billing details.");
    }

    const currentPeriodEnd = typeof subscription.current_period_end === "number"
        ? new Date(subscription.current_period_end * 1000).toISOString()
        : null;
    const admin = createAdminClient();
    const { error } = await admin.from("subscriptions").upsert({
        stripe_subscription_id: id,
        stripe_customer_id: customerId,
        user_id: userId,
        billing_cycle: recurring === "year" ? "yearly" : "monthly",
        status: typeof subscription.status === "string" ? subscription.status : "incomplete",
        current_period_end: currentPeriodEnd,
        updated_at: new Date().toISOString(),
    }, { onConflict: "stripe_subscription_id" });
    if (error) {
        console.error("Unable to save the Stripe subscription:", error);
        throw new Error("Subscription database update failed.");
    }
}

Deno.serve(async (request) => {
    if (request.method !== "POST") return jsonResponse({ error: "Method not allowed." }, 405);

    try {
        const body = await request.text();
        if (!await verifyStripeSignature(body, request.headers.get("Stripe-Signature"), requiredEnv("STRIPE_WEBHOOK_SECRET"))) {
            return jsonResponse({ error: "Invalid Stripe signature." }, 400);
        }
        const event = JSON.parse(body);
        const object = event.data?.object as Record<string, unknown> | undefined;
        if (event.type === "checkout.session.completed" && object?.mode === "subscription") {
            const userId = (object.metadata as Record<string, string> | undefined)?.supabase_user_id;
            const subscriptionId = typeof object.subscription === "string" ? object.subscription : null;
            if (!userId || !subscriptionId) {
                console.error("Completed Stripe Checkout session is missing its school or subscription ID.");
                return jsonResponse({ error: "Checkout session metadata is incomplete." }, 400);
            }
            await saveSubscription(await retrieveStripeSubscription(subscriptionId), userId);
        } else if (typeof event.type === "string" && event.type.startsWith("customer.subscription.") && object) {
            const subscriptionId = typeof object.id === "string" ? object.id : null;
            if (!subscriptionId) return jsonResponse({ error: "Subscription event is missing its ID." }, 400);
            await saveSubscription(await retrieveStripeSubscription(subscriptionId));
        }
        return jsonResponse({ received: true });
    } catch (error) {
        console.error("Stripe webhook processing failed:", error);
        return jsonResponse({ error: "Stripe event could not be processed." }, 500);
    }
});
