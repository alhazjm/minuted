# The iOS Shortcut — tap by tap (iOS 17/18/26)

This is the entire "app": nine-ish actions in the Shortcuts app. Budget 15 minutes.

Two things to know before you start. **You never choose a category** (Scripting, Device…) — every action below is found by tapping the **search bar at the top of the action picker** and typing its name. And **"Share Sheet" is not an action** — it is a setting on the shortcut itself (step 0), which is why it is not in the list.

**Have ready:** the fine-grained PAT (from a password manager, not from memory), your AssemblyAI API key, your GitHub username, and your repo name.

## 0. Create the shortcut and turn on Share Sheet

1. Shortcuts app → **Shortcuts** tab → **+** (top right). A blank editor opens.
2. Tap the shortcut name at the top → **Rename** → `Process Call`.
3. Tap the **ⓘ** (info) icon at the bottom of the editor (or the ˅ menu next to the name → Details).
4. Turn ON **Show in Share Sheet**. A "Receive … input from Share Sheet" block appears at the top.
5. In that block tap the highlighted **input types** and untick everything except **Media** and **Files**. Leave "If there's no input" as *Continue*. Tap **Done**.

From here, add actions in order: tap **Add Action** (or the search bar under the last action) → type the name → tap it. Each new action appends below the previous one.

## 1. Fetch the client list from GitHub

1. Search **`Get Contents of URL`** → add. URL:
   `https://api.github.com/repos/<OWNER>/<REPO>/contents/clients/index.json`
2. Tap **˅ (Show More)**. Method: **GET**. Under **Headers** tap **Add new header** twice:
   - `Authorization` · `Bearer <PAT>` (the word Bearer, a space, then the token)
   - `Accept` · `application/vnd.github+json`
3. Search **`Get Dictionary Value`** → add. **Get** *Value* for key `content` in *Contents of URL*.
4. Search **`Base64 Encode`** → add. Tap **Encode** in the sentence and switch to **Decode**. Input = the Dictionary Value from step 3.
5. Search **`Get Dictionary from Input`** → add (input = the decoded text).
6. Search **`Choose from List`** → add. Input = the dictionary from step 5. Prompt: `Which client?`
7. Search **`Get Dictionary Value`** → add. **Get** *Value* for key `slug` in *Chosen Item*. Long-press the result → **Rename** → `client`.
8. Search **`Get Dictionary Value`** → add. Key `speakers_max` in *Chosen Item*. Rename → `speakers`. The Action uses this number as the call's upper cap exactly as sent, and takes the lower bound from the client's `speakers_min`.

## 2. Ask for the title and build the date

9. Search **`Ask for Input`** → add. Type **Text**. Prompt: `Meeting title`. Rename result → `title`.
10. Search **`Format Date`** → add. Date = *Current Date*. **Show More** → Date Format **Custom** → format string `yyyy-MM-dd`. Rename result → `today`.

## 3. Upload the audio to AssemblyAI

11. Search **`Get Contents of URL`** → add. URL: `https://api.assemblyai.com/v2/upload`
    Show More → Method **POST**. Headers:
    - `Authorization` · `<ASSEMBLYAI_API_KEY>` (the raw key — NO "Bearer")
    - `Content-Type` · `application/octet-stream`
    **Request Body**: choose **File** (not Form, not JSON). Tap the File field → **Shortcut Input**. *File = raw bytes, which is what /v2/upload expects.*
12. Search **`Get Dictionary Value`** → add. Key `upload_url` in *Contents of URL* (from step 11). Rename → `upload_url`.

## 4. Fire the GitHub Action

13. Search **`Dictionary`** → add (this builds the payload). Add items (**+ Add new item** → Text):
    - `upload_url` → the `upload_url` variable
    - `client` → `client` variable
    - `title` → `title` variable
    - `date` → `today` variable
    - `speakers` → `speakers` variable
    Rename this dictionary → `payload`.
14. Search **`Dictionary`** → add another. Items:
    - `event_type` → Text `process-call`
    - `client_payload` → type **Dictionary** → the `payload` variable
15. Search **`Get Contents of URL`** → add. URL: `https://api.github.com/repos/<OWNER>/<REPO>/dispatches`
    Show More → Method **POST**. Headers:
    - `Authorization` · `Bearer <PAT>`
    - `Accept` · `application/vnd.github+json`
    - `Content-Type` · `application/json`
    **Request Body**: **JSON** → choose the dictionary from step 14 as the body.
16. Search **`Show Notification`** → add. Text: `Processing started` (insert the `client` and `title` variables if you like).

Tap **Done**. Test: Voice Memos → a recording → **Share** → scroll the share sheet → **Process Call**.

## Gotchas that account for 90% of failures

- Step 11's body type must be **File**. Form/multipart is wrong for /v2/upload.
- Step 15 returns **HTTP 204 with an empty body** on success. Shortcuts shows nothing — that IS success. Confirm in the repo's Actions tab: a run appears within seconds.
- Step 1 fails with 404 → the PAT is not scoped to your repo or lacks Contents permission.
- Step 15 fails with 404 → same cause (dispatch needs Contents: write). 422 → malformed payload — check `event_type` is at the top level of step 14's dictionary.
- Building the payload by hand in a **Text** action instead of steps 13–14? Keys must be exactly `"client"` / `"title"` — a stray colon inside the quotes (`"client:"`) is still valid JSON, GitHub returns 204, and the Action silently files the call under its defaults. Two "was empty in the payload" warnings in the run's annotations = key typo.
- No `date` in the payload → the Action uses today in `CALL_TZ` (repo variable). Runners are UTC; send `date` from the phone (step 10) if you record while travelling.
- The PAT and the AssemblyAI key sit inside the Shortcut as plain text. Both are scoped/rotatable; if the phone is lost, rotate both and the Shortcut simply stops working.
- Voice Memos shares `.m4a`; keep Voice Memos on **Compressed** rather than Lossless — same transcription quality, a fraction of the upload time.
- The workflow only fires from the repo's **default branch** — `repository_dispatch` ignores workflow files on other branches.
