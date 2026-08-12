/**
 * Standalone Apps Script latency probe — for the piggyback ask on #100.
 *
 * DO NOT paste this into the add-on probe project. It needs the
 * script.external_request scope, which would add a permission to the consent
 * screen that #100 is trying to measure in its minimal form. Create a SEPARATE
 * standalone script for this (script.new) and run it from the editor.
 *
 * Why this exists: #99 measured Gemini call latency from a local machine and
 * found a worst case of 5.52s against the 30-second add-on cap. That number is
 * a lower bound — it does not include what Apps Script itself adds when calling
 * out via UrlFetchApp from Google's infrastructure. This measures that delta.
 *
 * Setup:
 *   1. script.new, name it "S1_CS_15 Latency Probe".
 *   2. Paste this file over Code.gs.
 *   3. Project Settings → Script Properties → add property GEMINI_KEY with a
 *      working Gemini API key. (Do not paste the key into the source.)
 *   4. Run `probeLatency`, accept the consent prompt, then View → Logs.
 *   5. Paste the log output into issue #100.
 */

var MODEL = 'gemini-3.5-flash-lite';
var ENDPOINT = 'https://generativelanguage.googleapis.com/v1beta/models/' +
               MODEL + ':generateContent?key=';

// Roughly the "medium" thread from the #99 harness, so the numbers are comparable.
var THREAD = [
  'From: r.singh@example.edu',
  'Subject: Re: FIT3162 mid-semester pitch — slot swap?',
  '',
  'Hi Max,',
  '',
  'Our group is presenting in the 11am block on the 11th but two of our members',
  'have a clinical placement that morning that we cannot move. Would your group',
  'be open to swapping into the 11am slot and taking our 2pm one instead?',
  '',
  'I have checked with the tutor and she said it is fine as long as both groups',
  'agree and we tell her before the Friday before. Let me know either way.',
  '',
  'Thanks,',
  'Rav'
].join('\n');

function probeLatency() {
  var key = PropertiesService.getScriptProperties().getProperty('GEMINI_KEY');
  if (!key) {
    Logger.log('No GEMINI_KEY script property set — see the setup notes at the top.');
    return;
  }

  var payload = {
    contents: [{ parts: [{ text: 'Summarise this email thread in at most three bullet points.\n\n' + THREAD }] }],
    generationConfig: { maxOutputTokens: 2048 }
  };

  Logger.log('model=%s  runs=3', MODEL);

  for (var i = 0; i < 3; i++) {
    var t0 = Date.now();
    var res = UrlFetchApp.fetch(ENDPOINT + key, {
      method: 'post',
      contentType: 'application/json',
      payload: JSON.stringify(payload),
      muteHttpExceptions: true
    });
    var elapsed = Date.now() - t0;
    var code = res.getResponseCode();

    if (code !== 200) {
      // A non-200 here is itself a finding — record it verbatim on #100.
      Logger.log('run %s: HTTP %s in %sms — %s', i + 1, code, elapsed,
                 res.getContentText().slice(0, 300));
      continue;
    }

    var usage = JSON.parse(res.getContentText()).usageMetadata || {};
    Logger.log('run %s: HTTP 200 in %sms  (in=%s out=%s thinking=%s)',
               i + 1, elapsed, usage.promptTokenCount, usage.candidatesTokenCount,
               usage.thoughtsTokenCount || 0);
  }

  Logger.log('Compare against the #99 baseline for this model and thread size: ~1.06s.');
  Logger.log('Within a second or two → #99 budgets stand. Dramatically larger → #99 and #86 both need revisiting.');
}
