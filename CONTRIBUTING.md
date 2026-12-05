# Contributing

- Make a branch for your work (`git checkout -b feat/short-name`), push it, and open a pull request. Ask a teammate to look it over before merging.
- Run `pytest` before pushing. If you changed the web app, also run `npm run build` in `web/` (it type-checks too); CI runs both.
- Never commit `.env`, API keys, `.db` files, or real receipts. Use fake or redacted receipts in `data/samples/`.
