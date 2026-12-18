# Ekamyth architecture patterns

Standard architectures you can launch on your own infrastructure, one folder per pattern.

## Agent OS

- [API agents on Vercel](agent-os/vercel-api-agents/): your Vercel app's model calls go through an Agent OS gateway on your own server, which picks the model for each call, applies a policy on model calls and records each call. One command on the server; two settings and one line in the app.
