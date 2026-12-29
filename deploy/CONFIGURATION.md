# Configuration reference

Compose reads .env on the VPS. It passes explicit settings to the container. No developer .env is copied. Keep secrets out of environment variables, URLs and Git.

| Setting | Meaning |
|---|---|
| READER_IMAGE | Immutable local tag listed in IMAGE |
| READER_PUBLIC_URL | Initially https://reader-review.lawipac.com, later https://news.lawipac.com. One lowercase HTTPS origin, no slash or path. Exact Host and browser Origin checks apply |
| MINIFLUX_INSTANCE_ID | Stable original encryption identity, https://news.lawipac.com for the Windows installation. Never change when moving servers |
| MINIFLUX_URL | http://miniflux:8080 on the shared Docker network or a distinct trusted HTTPS origin on a future private VPS |
| READER_NETWORK | External application bridge, default reader-miniflux |
| READER_PORT | VPS listener port, default 8080 on loopback |
| READER_KOKORO_BASE_URL | English Studio, http://192.168.1.78:8880 |
| READER_TRANSLATION_BASE_URL | Translation Studio, http://192.168.1.78:8881 |
| READER_MANDARIN_BASE_URL | Mandarin Studio, http://192.168.1.78:8882 |
| READER_MEMORY and READER_CPUS | Container ceilings, defaults 2 GiB and 2 CPUs. Tune after measuring |
| TRAEFIK_NETWORK | Existing edge network, only with the Docker provider example |

Keep a single worker and replica. Compose fixes the site profile to all authenticated Miniflux accounts, with persistent Reader access restrictions. READER_DATA_DIR maps to /data and READER_SECRET_DIR maps to /keys. Set permissions for container UID and GID 10001. Account credentials depend on secrets/secrets/master.v1. Translation and Mandarin use secrets/translation.key and secrets/mandarin.key. The original English Studio protocol has no bearer key. Restrict access at the network boundary. Missing Studio keys disable access to those providers without preventing login.

Studio endpoints accept HTTPS origins or literal private IPv4 addresses on the matching port. These example LAN endpoints are configuration only. Plain HTTP exposes content and authorization headers to hosts able to observe the LAN. Prefer private HTTPS or an encrypted tunnel. If using the stated trusted LAN, allow only the VPS and necessary local clients. Never publish these services through the Reader hostname.

GET /api/health checks the process and build version. GET /api/ready checks the accounts store and frontend. Neither depends on external services. Administration → Reader build and AI services probes providers on demand using the authenticated, administrator-only /api/services endpoint. Audio and translation caches survive outages. Missing-item background work waits for disconnected services while authorization remains valid. Check paused, forced or ambiguous operations manually. Failed network calls do not become numerical validation failures. The Reader does not automatically switch providers to a cloud service.
