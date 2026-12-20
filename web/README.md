# web/: Enterprise AI Brain frontend

Next.js (App Router, TypeScript, Tailwind CSS). FastAPI is a JSON API; this app proxies
`/api/*` to it (see `next.config.ts`), so the HttpOnly session cookie and the CSRF header work
on a single origin with no CORS.

```sh
cp .env.example .env.local   # set API_ORIGIN; optionally DEMO_USER_PASSWORD for dev sign-in
npm install
npm run dev                  # http://localhost:3100
npm run lint && npm run typecheck && npm run build
```

Access control lives in the API. Pages hide tabs a role cannot use and return 404 for them,
but every rule is enforced by FastAPI on every request.
