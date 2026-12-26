# Astro stack pack

Written for: Astro 7

- [ ] **Static by default**: Components ship no JS unless they need it; `client:*` only on islands that must hydrate.
- [ ] **Directive choice**: `client:visible` or `client:idle` for below-the-fold or non-urgent islands; `client:load` only for what must work immediately.
- [ ] **Island props**: Serialisable (no functions, class instances, or circular data).
- [ ] **Prerender vs SSR**: On prerendered routes, `Astro.cookies`, request headers, and per-request data are build-time only; code that depends on them belongs on an SSR route. Reading cookies or headers there logs an `Astro.request.headers` warning at build; a layout, component, or middleware shared by both kinds of route guards the read with `Astro.isPrerendered` (`context.isPrerendered`).
- [ ] **Route cache (7+)**: `Astro.cache.set()` and `routeRules` never cover a page whose HTML depends on a cookie, a session, or the user: the in-memory provider serves the first visitor's page to everyone when the response has no `Vary: Cookie`. Such a route calls `Astro.cache.set(false)`.
- [ ] **Whitespace (7+)**: `compressHTML` defaults to `'jsx'`: a line break between inline elements, or between text and an inline element, renders no space. A needed space is written `{" "}`, unless the config sets `compressHTML: true`.
- [ ] **Valid markup (7+)**: Every non-void tag is closed (else the build fails), and nesting is valid HTML: the compiler no longer repairs a `<div>` inside a `<p>`, the browser does.
- [ ] **Markdown plugins (7+)**: remark and rehype plugins run only with `@astrojs/markdown-remark` installed and, instead of the deprecated `markdown.*Plugins` options, `markdown.processor: unified({ … })`; the default processor (Sätteri) takes its own plugins.
- [ ] **Reserved and removed (7+)**: `src/fetch.ts` is the advanced-routing entry, so a helper has another name (or the config sets `fetchFile`); `@astrojs/db`, the `TRANSITION_*` constants, and the graduated `experimental` flags are gone; `getContainerRenderer()` comes from `<integration>/container-renderer`.
- [ ] **CSS prefixes (7+)**: Production CSS targets the latest browsers and may lose vendor prefixes; a site that supports older ones sets `vite.build.cssTarget`. Check the build output, the dev server does not minify.
- [ ] **`set:html`**: Only with trusted or sanitised content.
- [ ] **Images**: Content images go through `astro:assets` (`<Image />`) with dimensions; files in `public/` are served unoptimised.
- [ ] **Env**: `PUBLIC_*` variables are exposed to the browser and fixed at build time; secrets never use that prefix.
- [ ] **Styles**: Component `<style>` stays scoped unless a global rule is intended and placed in a global stylesheet.
