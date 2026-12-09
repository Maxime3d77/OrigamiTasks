# OpenID Connect (Keycloak)

Configure in Administration → Authentification SSO. HTTPS and COOKIE_SECURE=true are required. The issuer, authorization endpoint, token endpoint and JWKS must use the same HTTPS origin. The runner must trust the provider TLS certificate. RS256 ID tokens, authorization code flow and PKCE S256 are required.

Example (replace with your own values):
- Issuer: https://identity.example.org/realms/example
- Public application URL: https://tasks.example.org
- Client ID: origamitasks
- Redirect URI: https://tasks.example.org/api/auth/sso/callback

In Keycloak create an OpenID Connect client, enable Client authentication and Standard flow, disable Direct access grants and implicit flow. Set the exact redirect URI; enable PKCE S256. Use the client secret from Credentials. Add a Group Membership mapper to the ID token with claim name groups; use full paths consistently or disable full group paths if names match LDAP. Ensure preferred_username and name are in the ID token. Map administrator, operator and viewer groups in OrigamiTasks (at least one required); unmatched users are refused. Each role accepts multiple exact group paths (add/remove individual groups in the SSO settings). Membership in any configured group grants that role; administrator takes priority over operator, then viewer. Groups are case-insensitive; local: is reserved. Existing single-group settings remain compatible. The API accepts a list of strings per role or a legacy single string; GET returns lists.

SSO accounts are provisioned on successful login, with the verified issuer and subject bound to their account. The optional LDAP association allows linking a previously known LDAP account by exact normalized login, ONLY for a trusted provider using the same authoritative directory and stable usernames. It is off by default. Local accounts are never linked. SSO-only accounts are not automatically LDAP accounts; use the standard LDAP/local login for those separate accounts. For linked LDAP accounts, groups and role are updated from the provider used at login; keep mappings consistent. Usernames cannot silently change and a second subject cannot claim an existing account. Local group memberships remain separate.

Save settings, then use Test discovery to validate the metadata endpoint. This does not test the secret, group claims or complete sign-in. Test with a separate browser window, keep an administrator local session available. Saving settings revokes all SSO sessions and pending flows. Logout terminates the OrigamiTasks session only; the provider session remains active. Revocation of IdP groups is evaluated at next authentication; this release has no back-channel logout or continuous IdP session validation. Secrets are encrypted in SQLite with the existing vault key, not returned by the API or stored in Git. For SSO-only accounts, group rights are managed at the IdP; local group membership is still possible.

Troubleshooting: inspect Administration → Journal d’audit → Sécurité, search for `sso`, or the container logs. Failed flows report the stage (start, discovery, token exchange, token validation or identity/groups) with redacted reasons. The public login failure remains generic. Never share callback URLs, authorization codes, tokens or client secrets. The discovery test reads saved settings, not unsaved form values.
