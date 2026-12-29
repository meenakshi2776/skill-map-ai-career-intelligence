# Privacy

- **Temporary only.** Resumes, job descriptions and listings are held in the memory of the server for the current session. The application does not write them to disk or a database, log their
  content or send them to another service.
- **Clearing.** "Clear my data" removes everything at once. Otherwise the data goes when Streamlit ends the session after the tab is closed, or when the server restarts.
- **No permanent storage** is offered or claimed. To keep a plan, download it.
- **Not shared between users.** Results computed from uploads are never placed in the shared cache.
- **Validation.** Files are checked by size (5 MB for documents, 10 MB for CSV), extension and content. Encrypted, damaged and image-only files are refused with an explanation.
  Text from files is escaped before display.
- **No accounts, advertising or analytics.** Streamlit usage statistics are switched off.
- **Hosting.** The hosting provider handles the traffic and may keep request logs under its own policy. Do not upload ID numbers or other details a resume does not need.
- **Repository.** It holds no real resumes and no secrets. `.gitignore` excludes `.env`, `secrets.toml` and upload folders. The bundled postings had e-mail addresses and phone numbers removed from their excerpts.
