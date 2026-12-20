# Demo script (about 10 minutes)

A walkthrough for showing the live app to someone. Each step says what to click, what to say,
and what to point at.

Live app: https://returns-review-ja-aygvcybdchf7hrau.westus3-01.azurewebsites.net

## Before you start

- **Open the site 2 minutes early.** The free Azure tier sleeps when idle, and the first load can
  take up to a minute.
- **Click any case once** to warm it up, then refresh.
- Each case click asks the AI for an explanation, so expect a **2–5 second** wait with a spinner.
- You can open a case directly with a link like `/?case=C04`.

## The one-sentence pitch (say this first)

> "This is a tool for a customer-support person reviewing return requests. **Python rules make the
> decision, the AI only writes a friendly explanation, and a human approves before anything goes
> out.**"

Point at the header subtitle: *"Rules decide. AI only explains. You approve."*

## Step 1: A normal case (C01), to tour the screen

**Click:** C01 in the left list.

**Say, moving top to bottom:**

1. **Green banner:** "The recommendation is *Eligible*. That sentence was written by Python, not
   the AI."
2. **Day bar:** "The customer asked 10 days after delivery, and the limit is 30."
3. **Order facts:** "These are real orders from a public Brazilian e-commerce dataset (Olist),
   looked up from the database. The 'assumed' tags mark values the dataset doesn't have, which I
   set on purpose and documented."
4. **How the rules decided:** "Every check is shown in order, ✓ passed or ✗ failed, so the
   decision is transparent."
5. **Policy & cited clauses:** "These are the exact policy rules that applied, with clause IDs.
   The policy is fictional and labeled that way."
6. **Reply & decision:** "The first sentence is from the rules; the rest is the AI's explanation.
   The reviewer can edit it, and nothing is sent automatically."

## Step 2: Same message, different results (C02, then C03)

**Click:** C02, then C03.

**Say:**

> "These customers wrote the **exact same message**, word for word, but they get different
> results because the facts differ."

- **C02:** "Not eligible: it's a health & beauty item, which the policy excludes for
  change-of-mind returns."
- **C03:** "Not eligible: this order is from 2017, so the older policy with only a **14-day**
  window applies, and the customer asked on day 20."

**The key point:** "If an AI read the message and decided, these would probably all get the same
answer. Here the facts decide."

## Step 3: The boundary case (C04)

**Click:** C04.

**Say:** "Day **30 of 30**, exactly the last allowed day. The bar says *'exactly on the last
eligible day'*. I defined the rule precisely: asking on the last day still counts."

To contrast, click **C06**: "Here it's day 15 when the limit is 14, so it's one day late and not
eligible."

## Step 4: Missing data (C07)

**Click:** C07.

**Say:** "This order is marked *delivered* in the real data, but the delivery date is blank. See
the red **Unknown**. The system **doesn't guess**: it sends the case to **Manual review**, a
purple banner."

## Step 5: The human override (C08), the most important part

**Click:** C08, which shows an amber "Evidence needed" banner.

**Say:** "This is a damage claim with no photo, so the rules say they need one."

Then show the override:

1. Under **Final result**, click **Eligible**. "Say the customer sent the photo by email, so I want
   to override."
2. A yellow box appears, and the button turns orange. Click **Save review with override**
   **without** typing a reason. "It won't let me save without a reason."
3. Type a reason like *"Customer emailed the photo"* and click save again.
4. Point at the **Audit trail**: "It records the original result, my new result, my reason and
   the time."

**Say:** "Approving only records the review. **No refund is issued and no email is sent.** The
tool doesn't touch money."

## Step 6: Enter your own cases (about 3 minutes)

Use the **"2 …or enter a case"** box. Click **Clear** before each case.

**What to know first:**

- The live site has only the **19 orders in the demo data**, not the full Olist archive. Any other
  order ID says "Order not found", which is expected.
- New cases are timed at **today**, years after every Olist delivery (2016–2018). So delivered
  orders correctly come back as past the return window.

**Say:** "New cases use today's date, and these real orders were delivered in 2017–2018. So the
tool will correctly say most are past the return window. The interesting part is how it handles
each case."

Do **Case A first, then Case B**: the normal flow, then the human-judgment flow.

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

**What you do:** leave Final result on **Not eligible (recommended)** and click
**Approve review**.

**Say:** "The rules are right here. It's a simple change of mind, far past the window, so I
approve the recommendation as is."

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

**What you do (the override):**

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
5. Point at the audit trail: **Manual review → Not eligible**, with your reason.

**Say:** "The rules correctly refused to guess, because the delivery date is missing. As the
human, I can see the order was canceled and never shipped, so it's not a return at all. I override
and record why. And notice the reply only says it was passed to payments: the tool never claims a
refund was made."

### Case C (optional): a damaged item with a photo (pc_gamer)

| Field | Value |
|---|---|
| Order ID | `4821d5af4c2ac98b0f70e47c5d845520` |
| Customer message | `The gaming accessory I ordered stopped working and the casing is cracked. I've attached a photo.` |
| Return reason | **Damaged item** |
| Evidence | **Photo provided** |

**Result:** red **Not eligible**, `OUTSIDE_RETURN_WINDOW`, policy BR-OLIST-v1.

- **Facts:** delivered 2017-05-02, category shows **pc_gamer** with a grey **untranslated** tag.

**Say:** "Two things here. First, the dataset has no English name for this category, so the tool
shows the Portuguese one and flags it instead of inventing a translation. Second, even with a
photo, timing is checked first, so it's still past the window."

Your demo reviews stay in the live audit trail, so anyone opening these orders later will see
them.

## Closing summary (say this at the end)

- **Real data:** order facts come from the Olist dataset. Messages and request dates are
  synthetic, and the policy is fictional, all clearly labeled.
- **Safe design:** the AI can't change the decision. If its text contradicts the rules or
  mentions refunds, it's thrown out and a labeled template is used instead.
- **Tested:** 35 automated tests, 100% accuracy on 15 labeled test cases, and a person reviewed
  every AI reply (13 agreed, 2 had minor wording issues).

## Questions you might get

| Question | Short answer |
|---|---|
| "Why not let the AI decide?" | AI can be inconsistent or invent facts. Return decisions need to be exact and explainable, so rules decide and the AI only explains. |
| "What if the AI writes something wrong?" | Automatic checks reject contradictions and refund claims, and a human approves every reply anyway. The manual review found 2 small wording issues, which shows why. |
| "Is the data real?" | Order facts are real (public Olist data). Customer messages, request dates and the policy are made up and labeled. |
| "What if the AI service is down?" | The app switches to a labeled template reply and keeps working. |
| "Does approving refund the money?" | No. It only records the reviewer's decision. There's no payment connection, by design. |

Demo reviews are saved to the live audit trail. Anyone who opens C08 afterwards will see the
override, which is a nice proof that it works.
