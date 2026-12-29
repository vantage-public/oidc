// The rules of every realm, as Keycloak has them.

// Keycloak lets everyone in a realm sign in to each of its clients. A grant row gives a role or
// groups; without one, a person still gets in, as a `member` with no groups.
fn grant(person, client) {
  #{ role: "member" }
}

// A first sign-in at the upstream finds the person by email in the realm's people table, the
// upstream being named after the realm. The default rule wants the email verified here too, and
// Noor's isn't: like Keycloak, the provider lets her in and tells the app so.
fn on_first_sign_in(upstream, claims) {
  let found = table(`${upstream}_person`).where("email", claims.email).first();
  if found == () {
    #{ refuse: "nobody here has that email" }
  } else {
    #{ link: found.id }
  }
}

// 11: how strong a sign-in was, weakest first. An app asks for one with `acr_values`; a sign-in
// at the upstream gets one only through the upstream's `acr_map` (api/vantage_oidc.yaml).
fn acr_levels() {
  ["pwd", "mfa"]
}

// Keycloak's `preferred_username`, which 04 shows: in these realms, the start of the email.
fn claims(person, client, grant) {
  #{ preferred_username: person.email.split("@")[0] }
}
