---
name: codex-with-chatimage
description: Use ChatGPT in Codex Desktop's in-app browser to generate or edit images, download the original image, verify it locally, and return an absolute project path and preview. Use when the user asks for C2CI, Codex with ChatImage, or ChatGPT-web image generation.
---

# Codex with ChatImage (C2CI)

ChatGPT draws. Codex delivers.

Use the signed-in ChatGPT website in Codex Desktop's in-app Browser. C2CI is independent of Codex with ChatGPT (C2C): never require, configure, or reuse a C2C planning conversation.

## Required outcome

Do not treat a rendered preview as completion. Finish only after the requested image is downloaded, copied to the requested project location, checked by `scripts/verify_image.py`, and reopened or shown to the user.

## Workflow

1. Read and follow the installed `control-in-app-browser` skill. Select `iab` explicitly and keep one C2CI ChatGPT tab marked for handoff while work is active.
2. Reuse the C2CI chat for follow-up edits in the same Codex task. Start a new ChatGPT chat for an unrelated image task. Do not use an existing C2C planning chat.
3. Confirm the ChatGPT interface is in Chat mode. If sign-in, CAPTCHA, or account action is required, leave the tab visible and ask the user for that single action.
4. Convert the request into a production prompt that preserves the user's subject, style, composition, aspect ratio, required text, exclusions, and target usage. Ask a question only when a missing choice would materially change the asset.
5. For text-to-image, submit a direct request to generate the image, not merely a prompt. For image editing, read the browser `file-uploads` documentation, upload the exact absolute reference path through the file chooser, confirm the attachment appears, then submit the edit instructions.
6. Wait by checking cheap DOM or accessibility state every 20–30 seconds. Never resend while ChatGPT says it is generating. Treat a visible generated-image element as generation success.
7. Download the generated image with the supported locator `downloadMedia()` action. Identify the newly downloaded file by timestamp; do not assume a filename.
8. Inspect the verified format and copy it to the user-requested destination, or default to `assets/generated/<descriptive-slug>.<verified-extension>` under the current workspace. Never overwrite an existing file silently; add a numeric suffix. Do not label JPEG/WebP bytes as PNG.
9. Run:

   ```text
   python <absolute-skill-directory>/scripts/verify_image.py <absolute-image-path>
   ```

   Resolve `<absolute-skill-directory>` from the directory containing this loaded `SKILL.md`; never assume the target project contains the verifier. Require exit 0, a complete supported PNG/JPEG/WebP structure, positive dimensions, and nonzero SHA-256. If a requested exact size was specified, require those dimensions.
10. Return the final absolute path, format, dimensions, byte size, SHA-256, and an inline preview. Preserve the C2CI chat only when another edit is likely.

## Failure handling

- If generation is still running, continue the same wait loop without opening another tab or sending again.
- If upload does not attach, reopen the add-files menu and use the documented file chooser flow once more after checking the current page state.
- If download completes but the file is not identifiable, compare the download directory before/after timestamps and sizes; do not use a screenshot as the deliverable.
- If verification fails, keep the failed file, report its path and failure, and retry the download once from the same generated image.
- Never read or export cookies, tokens, passwords, browser storage, or private session data.

## Reusable prompt

```text
Use $codex-with-chatimage to generate or edit the requested image in ChatGPT's web interface, download the original, save it inside this workspace, verify its format and dimensions, and return the absolute path plus an inline preview.
```
