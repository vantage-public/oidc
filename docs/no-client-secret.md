# Signing in without a client secret

In [01](../examples/01-sign-in/README.md) the app and the provider share a client secret. The app sends it to prove that it is the app. Someone has to store it, replace it now and then, and keep it from leaking.

The platform the app runs on, Kubernetes for instance, can vouch for the app instead. It writes a signed file that says which app this is and is valid for minutes. The app shows the provider that file. You tell the provider once which platform to trust and which of its apps yours is.

At a sign-in:

1. The person signs in at the provider, as before.
2. The provider sends their browser back to the app with a one-time code.
3. The app reads the file.
4. The app sends the provider the code and the file. The file goes where the secret would have gone.
5. The provider checks that the platform signed the file, that it names your app, that it is meant for this provider and that it hasn't expired.
6. The provider says who the person is, and the app decides who gets in.

The platform replaces the file before it expires, so there is nothing for you to rotate. This repo has no runnable example of it. We tried it with Keycloak and a stand-in for the platform, not on a real cluster.

## The app

`application.yaml` has `assertion_file:` in place of `client_secret:`:

```yaml
oidc_provider:
  issuer: "${profile.issuer}"             # ISSUER in the environment
  client_id: team-tools
  assertion_file: "${profile.token_file}" # TOKEN_FILE; read again at every use
```

## What's in the file

It holds a signed token, a JWT. On Kubernetes, these are some of the things inside:

```json
{
  "iss": "https://kubernetes.default.svc.cluster.local",
  "sub": "system:serviceaccount:team:team-tools",
  "aud": "https://login.example.com/realms/team",
  "iat": 1797986608,
  "exp": 1797987208
}
```

The cluster (`iss`) says that this is the service account `team-tools` in the namespace `team` (`sub`), and says it to this provider only (`aud`).

## Kubernetes

Give the app its own service account and have its token written into the pod, with the provider's issuer URL as `audience`:

```yaml
spec:
  serviceAccountName: team-tools
  containers:
    - name: team-tools
      env:
        - { name: ISSUER, value: https://login.example.com/realms/team }
        - { name: TOKEN_FILE, value: /var/run/secrets/provider/token }
      volumeMounts:
        - { name: provider-token, mountPath: /var/run/secrets/provider, readOnly: true }
  volumes:
    - name: provider-token
      projected:
        sources:
          - serviceAccountToken:
              path: token
              audience: https://login.example.com/realms/team
              expirationSeconds: 600      # the shortest Kubernetes allows; Keycloak takes up to 3600
```

Kubernetes [replaces the file](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/#serviceaccount-token-volume-projection) once 80% of that time has passed.

## Keycloak

- Add a [Kubernetes identity provider](https://www.keycloak.org/docs/latest/server_admin/index.html#_identity_broker_kubernetes) for your cluster. Its issuer is the `iss` in any of the cluster's service account tokens. For a managed cluster with an external issuer, the Keycloak guide says to leave the issuer empty and give a discovery URL.
- On the client's Credentials tab, choose "Signed JWT - Federated", that identity provider, and the subject `system:serviceaccount:<namespace>:<service account>`.
- In a realm that already existed, you may have to add "Signed JWT - Federated" to the client authentication flow, as an alternative step. The same guide explains how.
- Keycloak must be able to fetch the cluster's public keys. Many managed clusters publish them on the internet. Others serve them only to callers inside the cluster.

For a platform that isn't Kubernetes but publishes its public keys, add an "OpenID Connect" identity provider and turn on its support for client assertions. Also allow them to be re-used, because the app sends the same file until the platform replaces it. Hide this provider on the login page, or it appears on the sign-in form.

## Other providers

They have their own name for this, often "workload identity federation" or "federated credentials". Some want a fixed `audience` of their own in place of their issuer URL.

## The login cookie key

One secret is left, and the provider never sees it. A server without `--localhost` needs a key for its login cookie, which it otherwise makes from the client secret. Make one with `openssl rand -base64 32` and set it as `SECRET_LOGIN_COOKIE` from your secret store. Then name it in `api/public.yaml`, in place of `login: true`:

```yaml
auth:
  session: { sign_in: [sign_in], login: { cookie_key: "${secret.login_cookie}" } }
```

The rest of 01's [Before you deploy](../examples/01-sign-in/README.md#before-you-deploy) still applies, without `SECRET_OIDC_CLIENT`.

## Good to know

- The file is needed when someone signs in, and when the app renews tokens it keeps (`keep_tokens`, as in [05](../examples/05-token-relay/README.md)). Otherwise a session doesn't depend on it.
- The app starts even if the file isn't there. A wrong path shows at the first sign-in, in the log.
- When the provider refuses the file, the app's log has its answer, `invalid_client`. Keycloak's log has the reason, such as `Token is not active` for an expired file.
- Whoever can read the file can pose as the app until the token expires. That is minutes. A leaked client secret works until someone replaces it.
- Anyone who may start pods or create service account tokens in that namespace can pose as the app too. Limit who can, and give no other app this service account.
