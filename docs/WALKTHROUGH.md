# Try it yourself: step-by-step walkthrough (about 10 minutes)

- Live app: https://returns-review-ja-aygvcybdchf7hrau.westus3-01.azurewebsites.net
- Code: https://github.com/Dj112002/returns-refund-review-tool

## What this app does

It is a review screen for a customer-support person handling return requests. Python rules decide
whether a return is eligible, using real order facts; an AI only writes a friendly explanation; and
a person approves or overrides the result before anything is recorded. Approving does not issue a
refund or send an email.

## Before you start

- **The first load can take up to a minute.** The site runs on Azure's free tier, which sleeps
  when nobody has used it for a while.
- Each case you open asks the AI for an explanation, so expect a **2–5 second** wait with a
  spinner.
- You can open a case directly with a link like `/?case=C04`.
- The live site has only the **19 orders in the demo data**, not the full Olist archive.
- New cases you enter are timed at **today's date**.
- The return policy is **fictional** and labeled that way in the app.

## Step 1: A normal case (C01), to tour the screen

**Click** C01 in the left list. Then read the screen from top to bottom:

1. **Green banner:** the recommendation is *Eligible*. This sentence is written by Python, not the
   AI.
2. **Day bar:** the customer asked 10 days after delivery, and the limit is 30.
3. **Order facts:** real orders from a public Brazilian e-commerce dataset (Olist), looked up from
   the database. The "assumed" tags mark values the dataset doesn't have; these were set on purpose
   and are documented.
4. **How the rules decided:** every check is shown in order, ✓ passed or ✗ failed.
5. **Policy & cited clauses:** the exact policy rules that applied, with clause IDs.
6. **Reply & decision:** the first sentence comes from the rules; the rest is the AI's
   explanation. You can edit it, and nothing is sent automatically.

## Step 2: Same message, different results (C02, then C03)

**Click** C02, then C03. These customers wrote the **exact same message**, word for word, but get
different results because the order facts differ:

- **C02:** Not eligible. It's a health & beauty item, which the policy excludes for
  change-of-mind returns.
- **C03:** Not eligible. This order is from 2017, so the older policy with only a **14-day**
  window applies, and the customer asked on day 20.

This shows that the facts decide the result, not the wording of the message.

## Step 3: The boundary case (C04)

**Click** C04. You'll see day **30 of 30**, exactly the last allowed day. The bar says *"exactly on
the last eligible day"*: asking on the last day still counts.

For contrast, **click** C06: day 15 when the limit is 14, so it's one day late and not eligible.

## Step 4: Missing data (C07)

**Click** C07. This order is marked *delivered* in the real data, but the delivery date is blank,
so you'll see a red **Unknown**. The system doesn't guess: it sends the case to **Manual review**
(a purple banner).

## Step 5: The human override (C08)

**Click** C08. You'll see an amber **"Evidence needed"** banner: this is a damage claim with no
photo, so the rules ask for one.

Now try overriding it (imagine the customer sent the photo by email):

1. Under **Final result**, click **Eligible**.
2. A yellow box appears and the button turns orange. Click **Save review with override**
   **without** typing a reason. It won't let you save without a reason.
3. Type a reason like *"Customer emailed the photo"* and click save again.
4. Look at the **Audit trail**: it records the original result, your new result, your reason and
   the time.

Approving only records the review. **No refund is issued and no email is sent.**

## Step 6: Enter your own cases (about 3 minutes)

Use the **"2 …or enter a case"** box. Click **Clear** before each case.

**What to know first:**

- Only the **19 orders in the demo data** are available. Any other order ID says "Order not
  found", which is expected.
- New cases are timed at **today**, years after every Olist delivery (2016–2018). So delivered
  orders correctly come back as past the return window. The interesting part is how each case is
  handled.

Try **Case A first, then Case B**: the normal flow, then the human-judgment flow.

### Case A: you agree (electronics)

| Field | Value |
|---|---|
| Order ID | `010c995323bc17d8156fbe2c37fed63e` |
| Customer message | `Hi, I bought these earphones but I don't really use them. Can I return them and get my money back?` |
| Return reason | **Change of mind** |
| Evidence | **No evidence** |

**Result:** red **Not eligible**, `OUTSIDE_RETURN_WINDOW`, policy **BR-OLIST-v1**.

- **Facts:** purchased 2017-03-25, delivered 2017-03-31, category *electronics*, customer state SP.
- **Rules:** the older 14-day policy applies, and the request (today) is years after delivery.

**What to do:** leave Final result on **Not eligible (recommended)** and click
**Approve review**. It's a simple change of mind, far past the window, so the recommendation is
right as is.

### Case B: you override (housewares, canceled order)

| Field | Value |
|---|---|
| Order ID | `00310b0c75bb13015ec4d82d341865a4` |
| Customer message | `Hello, my order shows as canceled and I never received anything. Can you please check what happened with my payment?` |
| Return reason | **Other** |
| Evidence | **No evidence** |

**Result:** purple **Manual review**, `DELIVERY_DATE_UNKNOWN`, policy **BR-OLIST-v2**.

- **Facts:** status *canceled*, delivery date shows a red **Unknown**, category *housewares*,
  customer state MG.
- **Rules:** with no delivery date, the rules can't decide, so they send it to a person.

**What to do (the override):** the order was canceled and never shipped, so it isn't a return at
all.

1. Under Final result, click **Not eligible**.
2. In the yellow box, type the reason:
   `Order was canceled before delivery, so there is no item to return. This is not a return case. Forward to the payments team to check the cancellation.`
3. Replace the reply text with:

   ```
   Hello,

   Your order 00310b0c75bb13015ec4d82d341865a4 was canceled before it was delivered, so there is no item to return. We have passed your message to our payments team, who will check the status of the cancellation and contact you.

   Kind regards,
   Returns Support Team
   ```

4. Click the orange **Save review with override**.
5. Look at the audit trail: **Manual review → Not eligible**, with your reason.

Notice the reply only says the message was passed to payments: it never claims a refund was made.

### Case C (optional): a damaged item with a photo (pc_gamer)

| Field | Value |
|---|---|
| Order ID | `4821d5af4c2ac98b0f70e47c5d845520` |
| Customer message | `The gaming accessory I ordered stopped working and the casing is cracked. I've attached a photo.` |
| Return reason | **Damaged item** |
| Evidence | **Photo provided** |

**Result:** red **Not eligible**, `OUTSIDE_RETURN_WINDOW`, policy BR-OLIST-v1.

- **Facts:** delivered 2017-05-02, category shows **pc_gamer** with a grey **untranslated** tag.
- The dataset has no English name for this category, so the app shows the Portuguese one and flags
  it instead of inventing a translation.
- Even with a photo, timing is checked first, so it's still past the window.

## Good to know

Reviews you save stay in the live audit trail, so anyone who opens the same case or order later
will see them (for example, an override on C08).
