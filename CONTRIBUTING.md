# Contributing

Thanks for helping keep this the most trustworthy free SEO backlink directory on GitHub. Quality and accuracy matter more than the number of listings, so every submission is reviewed by hand and checked against the live website.

## What belongs on this list

A source is accepted when **all** of the following are true:

1. **Legitimate and public.** It is a real directory, launch platform, review site, community or similar that anyone can visit. No private networks, link farms or doorway pages.
2. **Genuinely free.** There is a free submission or publication option. No mandatory payment, credit card or temporary trial. Optional paid tiers are fine.
3. **A real backlink.** A public example of an *existing free listing* links out to an external site.
4. **A direct submission URL.** It must lead to the place where a person can submit, not just a home page.
5. **Honest about the link.** Both dofollow and nofollow are welcome. Verify the outbound link's HTML attributes (see below); do not rely on marketing claims.
6. **All conditions disclosed.** Badge exchanges and reciprocal links are allowed if clearly disclosed. So are minimum DR, traffic or upvote thresholds, account or phone verification and ownership checks. Every condition goes in the **Requirements** column.
7. **Current DR.** Provide the current Ahrefs Domain Rating **and the date you measured it**. DR is not a reason to reject a source, but it decides which section the source goes into.

Rejected: duplicates, unrelated products, misleading claims, sources whose free option does not exist or is only a trial, and sites that only sell links.

## Disclosure rules

- **Affiliation.** Say whether you own, work for or are paid by the submitted website. Affiliation does not disqualify you, but hiding it does.
- **Referral and affiliate links.** Do not add affiliate or referral parameters (for example `?ref=`) to a submission URL without maintainer approval. Existing intentional referral links stay as they are.

## How to verify the outbound link

Open a public listing of *someone else's* website on the source, then inspect the outbound link in the page source or browser dev tools:

- No `rel="nofollow"`, `ugc` or `sponsored` on the link means **dofollow**.
- `rel="nofollow"` (alone or combined) means **nofollow**.
- If you cannot verify it, use `❔ unverified`. Never guess.

A quick check in the browser console on the listing page:

```js
[...document.querySelectorAll('a[href]')]
  .filter(a => a.hostname !== location.hostname)
  .map(a => `${a.hostname} rel=${a.getAttribute('rel') || '(none)'}`)
```

## How to add an entry

1. Add **one row** to the README table whose DR range matches. Keep each table sorted by DR from high to low.
2. Use the existing columns: `| Name | DR | Category | Follow | Requirements | Link |`.
   - **Follow** is exactly one of `✅ dofollow`, `➖ nofollow` or `❔ unverified`.
   - **Requirements** lists every condition, or `–` if there are none.
   - **Link** is `[Submit](direct-submission-url)` using `https://` where possible.
3. Do **not** change the README badges or counters by hand unless the validator tells you to. Run the checks locally first:

   ```bash
   python scripts/validate_readme.py
   ```

4. Open a pull request and fill in the template. One source per pull request keeps reviews quick.

## How entries are verified

- **On every pull request** a validation workflow checks the table structure, duplicate names and normalized URLs, DR ranges and sorting, required fields, URL formatting and that the README counters match the tables. It never runs submitted code with write permissions.
- **Every month** (and on demand) an audit workflow requests every submission URL, retries transient failures, flags broken links and suspicious redirects, and updates a single tracking issue. It never deletes entries automatically.
- **A maintainer** reviews each report. A 403, timeout or CAPTCHA alone is never treated as proof a site is dead. Sites with paused submissions move to *Temporarily unavailable*, and confirmed dead, irrelevant or paid-only sources are removed.
- **DR values** are contributor-reported and are not re-measured automatically. Entries without a verified link type are marked `❔ unverified`.

## Review outcome

- **Merged** when the free route, the link type and the disclosures are verified.
- **Changes requested** when evidence is missing. A short comment says exactly what is needed.
- **Closed** for spam, unrelated products or sources without a free option.

Issues are for reporting a dead link or a wrong entry. Please do not use them to promote your own site.
