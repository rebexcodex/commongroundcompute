// Visit counts with PostHog, on every page of the site.
//
// Set up so that visitors stay anonymous: no cookies or browser storage, no
// session recordings, no click or form tracking. It sends page views only.
// The footer's Privacy note describes this, so if you change what is collected
// here, change the note too (index.html and scripts/rubric_sync.py).
//
// PostHog must also have "Enable cookieless tracking" turned on under
// Settings > Project > Web analytics, or it drops these events.
(function () {
  // The project's public token (starts with "phc_"). It is safe to publish.
  // While this is empty, nothing loads and nothing is sent.
  var TOKEN = "phc_mqt93VU5vFMwzaKhRBjjZyHZMZUpghFUTRmLreAMG5Au";
  // "us" or "eu", matching where the PostHog project is hosted.
  var REGION = "us";

  if (!TOKEN) return;
  // Count the live site only, not local copies or previews.
  if (location.hostname !== "commongroundcompute.org") return;
  // PostHog's own Do Not Track option has no effect in cookieless mode, so check here.
  if (navigator.doNotTrack === "1" || navigator.globalPrivacyControl) return;

  function load() {
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://" + REGION + "-assets.i.posthog.com/static/array.js";
    s.onload = function () {
      window.posthog.init(TOKEN, {
        api_host: "https://" + REGION + ".i.posthog.com",
        defaults: "2026-08-30",
        cookieless_mode: "always",
        person_profiles: "never",
        capture_pageview: true,
        capture_pageleave: true,
        autocapture: false,
        rageclick: false,
        capture_heatmaps: false,
        capture_dead_clicks: false,
        capture_performance: false,
        capture_exceptions: false,
        disable_session_recording: true,
        disable_surveys: true,
        disable_product_tours: true,
        disable_conversations: true,
        disable_web_experiments: true,
        advanced_disable_flags: true,
        disable_external_dependency_loading: true,
        // Leave ad click IDs out of page addresses.
        mask_personal_data_properties: true
      });
    };
    document.head.appendChild(s);
  }
  // Wait until the page has loaded, so this never slows it down on a phone.
  if (document.readyState === "complete") load();
  else window.addEventListener("load", load);
})();
