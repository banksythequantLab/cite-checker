#!/bin/bash
# cite_regress.sh - one command to prove the citation checker still behaves after any change.   exit 0 = all good
#  1. the test draft gives exactly the saved result (tests/expected_draft.txt)
#  2. real New York opinions (4 random samples, ~800 citations): none may come back WRONG CASE or NOT FOUND
#  3. with the nationwide index installed: the mixed brief gives the saved statuses (tests/expected_smoke.txt)
# After an INTENDED change in behaviour, re-save the expectations with:  cite_regress.sh --accept
cd /opt/banksy/lex || exit 2; PY=./venv/bin/python; fail=0
counts(){ sed -E "s/in [0-9]+ opinions/in N opinions/; s/\([0-9]+ times\)/(N times)/"; }   # the library grows daily: how often a cite is printed is not a regression
draft(){ $PY cite_check.py tests/cite_test_draft.txt 2>&1 | sed '$d'; }
smoke(){ $PY cite_check.py citepub/smoke_brief.txt --json 2>/dev/null | $PY -c "
import json,sys
for c in json.load(sys.stdin)['citations']: print(c['status'], '|', c.get('name') or c.get('kind'), '|', c['cite'], '|', [q['result'] for q in c.get('quotes', [])])"; }
have_nat(){ [ -f national/READY ] && [ -f citepub/smoke_brief.txt ]; }
if [ "${1:-}" = "--accept" ]; then
  draft > tests/expected_draft.txt; have_nat && smoke > tests/expected_smoke.txt
  ACCEPT_RATES=1
fi
if [ "${1:-}" = "--accept" ] && false; then :
  echo "expectations saved"; exit 0
fi
if diff <(draft | counts) <(counts < tests/expected_draft.txt) > /tmp/cite_regress_draft.diff; then echo "1 test draft: same as expected"; else echo "1 test draft: CHANGED (see /tmp/cite_regress_draft.diff)"; fail=1; fi
: > /tmp/cite_regress_totals.txt; bad=0; n=0
for s in "" q7 zz m3; do
  out=$(SALT=$s bash tests/cite_falsealarm.sh 2>&1); t=$(echo "$out" | grep '^TOTAL')
  echo "$t" >> /tmp/cite_regress_totals.txt
  n=$((n + $(echo "$t" | grep -o "[0-9]\+" | head -n -1 | awk '{s+=$1}END{print s+0}')))
  b=$(echo "$out" | grep -c -E '^  (mismatch|not_found) '); bad=$((bad + b))
  [ "$b" -gt 0 ] && echo "$out" | grep -A3 -E '^  (mismatch|not_found) ' | cut -c1-200
done
if [ $bad -eq 0 ]; then echo "2 real opinions: $n citations, no false WRONG CASE / NOT FOUND"; else echo "2 real opinions: $bad FALSE ALARMS in $n citations"; fail=1; fi
if have_nat && [ -f tests/expected_smoke.txt ]; then
  if diff <(smoke) tests/expected_smoke.txt > /tmp/cite_regress_smoke.diff; then echo "3 nationwide brief: same as expected"; else echo "3 nationwide brief: CHANGED (see /tmp/cite_regress_smoke.diff)"; fail=1; fi
else echo "3 nationwide brief: skipped (nationwide index not installed)"; fi
# 4. citations a court lists as nonexistent (Phoenix Fashion v. Saadia, 2d Cir. Nov 17 2026) must not be verified by that very
#    decision, while real cases cited in the same sanctions context still verify (bug found Nov 28 2026)
if grep -q "Phoenix Fashion" <(echo "select 1" >/dev/null; $PY -c "import sys;sys.path.insert(0,'.');import lex_ask as L;print(L.db().execute(\"select count(*) from opinions where case_name ilike 'Phoenix Fashion%Saadia%'\").fetchone()[0] and 'Phoenix Fashion')" 2>/dev/null); then
  printf '%s\n' "XYZ Corp. v. ABC Inc., 987 F.3d 123 (2d Cir. 2022); Doe v. Smith, 456 F.3d 789 (2d Cir. 2021); Smith v. Jones, 789 F.2d 123 (2d Cir. 2021). Park v. Kim, 91 F.4th 610 (2d Cir. 2024); Mata v. Avianca, Inc., 678 F. Supp. 3d 443 (S.D.N.Y. 2023)." > /tmp/cite_regress_fake.txt
  got=$($PY cite_check.py /tmp/cite_regress_fake.txt --json 2>/dev/null | $PY -c "import json,sys;print(' '.join(c['status'] for c in json.load(sys.stdin)['citations']))")
  if [ "$got" = "not_found not_found not_found verified verified" ]; then echo "4 fabricated citations a court disavowed: flagged, real ones verified"; else echo "4 fabricated citations a court disavowed: WRONG ($got)"; fail=1; fi
else echo "4 fabricated citations: skipped (Phoenix Fashion order not in the library)"; fi
# 5. pin cites (Nov 30 2026): a quotation on the cited page passes, one pinned to the wrong page is flagged
if have_nat; then
  printf '%s\n' '"A claim has facial plausibility when the plaintiff pleads factual content that allows the court to draw the reasonable inference that the defendant is liable for the misconduct alleged." Ashcroft v. Iqbal, 556 U.S. 662, 670 (2009). A complaint needs "enough facts to state a claim to relief that is plausible on its face." Bell Atlantic Corp. v. Twombly, 550 U.S. 544, 570 (2007).' > /tmp/cite_regress_pin.txt
  got=$($PY cite_check.py /tmp/cite_regress_pin.txt --json 2>/dev/null | $PY -c "import json,sys;print(' '.join(c['status']+':'+','.join(q.get('pin','-') for q in c.get('quotes',[])) for c in json.load(sys.stdin)['citations']))")
  if [ "$got" = "check:wrong verified:ok" ]; then echo "5 pin cites: wrong page flagged, right page confirmed"; else echo "5 pin cites: WRONG ($got)"; fail=1; fi
fi
# 6. overruled warning (Nov 30 2026): a case a later court says was overruled is flagged; the overruling case is not
printf '%s\n' 'People v. Bartolomeo, 53 N.Y.2d 225 (1981). Battalla v. State of New York, 10 N.Y.2d 237 (1961). Leon v. Martinez, 84 N.Y.2d 83 (1994).' > /tmp/cite_regress_neg.txt
got=$($PY cite_check.py /tmp/cite_regress_neg.txt --json 2>/dev/null | $PY -c "import json,sys;print(' '.join(c['status']+(':neg' if any('overruled' in n for n in c.get('notes',[])) else '') for c in json.load(sys.stdin)['citations']))")
if [ "$got" = "check:neg verified verified" ]; then echo "6 overruled cases: flagged, good law left alone"; else echo "6 overruled cases: WRONG ($got)"; fail=1; fi
# 7. footnotes as the Word add-in sends them (Dec 1 2026): the "[Footnote N]" label never joins a case name, and Id. in a
#    footnote refers to the citation just before it in reading order
printf '%s\n\n%s\n\n%s\n\n%s\n\n%s\n\n%s\n' 'Plaintiff relies on Bell Atlantic Corp. v. Twombly, 550 U.S. 544 (2007).' '[Footnote 1]' 'Id. at 570.' 'Defendant relies on Ashcroft v. Iqbal, 556 U.S. 662 (2009).' '[Footnote 2]' 'Ashcroft v. Iqbal, 556 U.S. 662, 678 (2009).' > /tmp/cite_regress_fn.txt
got=$($PY cite_check.py /tmp/cite_regress_fn.txt --json 2>/dev/null | $PY -c "
import json,sys
out=[]
for c in json.load(sys.stdin)['citations']:
    ref=[n for n in c.get('notes',[]) if n.startswith('Id.')]
    out.append(c['status']+('>'+('Twombly' if 'Twombly' in ref[0] else 'other') if ref else '')+('!label' if 'Footnote' in (c.get('name') or '') else ''))
print(' '.join(out))")
if [ "$got" = "verified short>Twombly verified verified" ]; then echo "7 footnotes: labels kept out of case names, Id. resolves in reading order"; else echo "7 footnotes: WRONG ($got)"; fail=1; fi
# 8. Word autocorrect (Dec 2 2026): "Corp. v." typed in Word becomes "Corp. V." - still read as the case name; "vs." too
printf '%s\n' 'Bell Atlantic Corp. V. Twombly, 550 U.S. 544 (2007). Ashcroft vs. Iqbal, 556 U.S. 662 (2009). Bell Atlantic Corp. V. Smithers, 556 U.S. 662 (2009).' > /tmp/cite_regress_capv.txt
got=$($PY cite_check.py /tmp/cite_regress_capv.txt --json 2>/dev/null | $PY -c "import json,sys;print(' '.join(c['status'] for c in json.load(sys.stdin)['citations']))")
if [ "$got" = "verified verified mismatch" ]; then echo "8 Word's capital V. and vs.: read as v., a wrong pairing still caught"; else echo "8 Word's capital V. and vs.: WRONG ($got)"; fail=1; fi
# 9. Westlaw citations (Dec 2 2026): a real WL decision is confirmed by name + court + date and its quote checked; an invented one
#    is reported as not in the library; a court outside New York / 2d Cir. is left to Westlaw
printf '%s\n' 'See Park v. Kim, 2022 WL 3643966, at *2 (E.D.N.Y. Aug. 24, 2022). A district "court has wide discretion in determining whether spoliation sanctions are appropriate." Ungar v. City of New York, No. 21-1384-cv, 2022 WL 10219749, at *1 (2d Cir. Oct. 18, 2022). But see Zorblatt v. Quintessa Holdings, 2025 WL 1234567, at *3 (S.D.N.Y. Mar. 4, 2025). Accord Smith v. Jones, 2024 WL 7654321 (N.D. Cal. Jan. 5, 2024).' > /tmp/cite_regress_wl.txt
got=$($PY cite_check.py /tmp/cite_regress_wl.txt --json 2>/dev/null | $PY -c "
import json,sys
print(' '.join(c['status']+':'+','.join(q['result'] for q in c.get('quotes',[]))+(':absent' if any(n.startswith('no decision named') for n in c.get('notes',[])) else '') for c in json.load(sys.stdin)['citations']))")
if [ "$got" = "verified: verified:exact not_covered::absent not_covered:" ]; then echo "9 Westlaw citations: real ones confirmed by name, court and date; an invented one reported absent"; else echo "9 Westlaw citations: WRONG ($got)"; fail=1; fi
# 11. Westlaw short forms and record Id. (Dec 3 2026): "Park, 2022 WL 3643966, at *3" points back to the full cite; an Id. after a
#     record citation (ECF, exhibit...) is not checked against the last case
printf '%s\n' 'See Park v. Kim, 2022 WL 3643966, at *2 (E.D.N.Y. Aug. 24, 2022). Park, 2022 WL 3643966, at *3. Bell Atlantic Corp. v. Twombly, 550 U.S. 544 (2007). She says "the police have done nothing despite reports of it." (ECF 9, at 1.) She adds that "nothing at all was done about any of the reports." (Id.)' > /tmp/cite_regress_wls.txt
got=$($PY cite_check.py /tmp/cite_regress_wls.txt --json 2>/dev/null | $PY -c "import json,sys;print(' '.join(c['status'] for c in json.load(sys.stdin)['citations']))")
if [ "$got" = "verified short verified short" ]; then echo "11 Westlaw short forms and record Id.: resolved, nothing flagged"; else echo "11 Westlaw short forms and record Id.: WRONG ($got)"; fail=1; fi
# 12. catching fakes (Dec 4 2026): 17 citations that court decisions in the library call nonexistent (tests/fake_citations.tsv).
#     All 13 non-Westlaw ones must be caught; the real cases those same decisions cite must not be called fake (at most 1 known
#     leftover). The 4 Westlaw ones are not catchable (Westlaw-only rulings are often missing from CourtListener).
rc=$($PY tests/fake_recall.py 2>/dev/null | tail -1); fp=$($PY tests/fake_precision.py 2>/dev/null | tail -1)
read _ caught total <<< "$rc"; read _ falses <<< "$fp"
if [ "${caught:-0}" -ge 13 ] && [ "${falses:-99}" -le 1 ]; then echo "12 catching fakes: $caught of $total court-identified fakes caught; real cases in those decisions wrongly called fake: $falses"
else echo "12 catching fakes: WORSE ($caught of $total caught, $falses real cases called fake)"; fail=1; fi
# 13. synthetic mistakes (Dec 4 2026): 30 real citations from the library, each also given a swapped case name, a moved page, a
#     moved volume and an invented quotation (tests/synthetic_fakes.py, fixed seed). The real ones must stay OK; each kind of
#     mistake must be flagged at least 28 times in 30.
syn=$($PY tests/synthetic_fakes.py 30 2>/dev/null | grep '^SYNTH'); bad13=""
while read _ kind got tot; do
  if [ "$kind" = "control" ]; then [ "$got" -le 1 ] || bad13="$bad13 control:$got/$tot"; else [ "$got" -ge 28 ] || bad13="$bad13 $kind:$got/$tot"; fi
done <<< "$syn"
if [ -n "$syn" ] && [ -z "$bad13" ]; then echo "13 synthetic mistakes: $(echo "$syn" | awk '{printf "%s %s/%s  ", $2, $3, $4}')(control = real citations wrongly flagged)"
else echo "13 synthetic mistakes: WORSE ($bad13)"; fail=1; fi
# 10. false-alarm rates (Dec 3 2026): every citation in a real court opinion is presumed genuine, so a CHECK there is a false
#     alarm. NY state opinions come from step 2; federal ones (2d Cir., S.D.N.Y., E.D.N.Y.) from the nationwide text copy.
#     Fails when false WRONG CASE / NOT FOUND in federal opinions, or either CHECK rate, rises above the saved baseline.
if have_nat; then
  for s in f1 f2 f3; do SALT=$s $PY tests/cite_fedsample.py 2>/dev/null | grep '^FEDTOTAL'; done > /tmp/cite_regress_fed.txt
  rates=$($PY - <<'PY'
import json, ast, re
def tally(lines, fed):
    t = {}
    for ln in lines:
        d = json.loads(ln.split(" ", 1)[1].rsplit(" opinions", 1)[0]) if fed else ast.literal_eval(re.search(r"(\{.*\})", ln).group(1))
        for k, v in d.items(): t[k] = t.get(k, 0) + v
    full = sum(v for k, v in t.items() if k != "short") or 1
    return t.get("check", 0) / full, t.get("mismatch", 0) + t.get("not_found", 0), full
ny = tally([l for l in open("/tmp/cite_regress_totals.txt") if l.strip()], False)
fed = tally([l for l in open("/tmp/cite_regress_fed.txt") if l.strip()], True)
print("%.4f %.4f %d %d %d" % (ny[0], fed[0], fed[1], ny[2], fed[2]))
PY
)
  read ny_r fed_r fed_bad ny_n fed_n <<< "$rates"
  if [ "${ACCEPT_RATES:-}" = "1" ]; then echo "$ny_r $fed_r $fed_bad" > tests/expected_rates.txt; echo "rates saved: $rates"; exit 0; fi
  if [ -f tests/expected_rates.txt ]; then
    read b_ny b_fed b_bad < tests/expected_rates.txt
    verdict=$($PY -c "print('ok' if $ny_r <= $b_ny + 0.015 and $fed_r <= $b_fed + 0.02 and $fed_bad <= $b_bad else 'WORSE')")
    line=$(printf "CHECK on %.1f%% of %d NY citations (baseline %.1f%%), %.1f%% of %d federal (baseline %.1f%%); false WRONG CASE/NOT FOUND federal: %d (baseline %d)" \
      $($PY -c "print($ny_r*100)") $ny_n $($PY -c "print($b_ny*100)") $($PY -c "print($fed_r*100)") $fed_n $($PY -c "print($b_fed*100)") $fed_bad $b_bad)
    if [ "$verdict" = "ok" ]; then echo "10 false-alarm rates: $line"; else echo "10 false-alarm rates: WORSE - $line"; fail=1; fi
  else echo "10 false-alarm rates: no baseline yet (run --accept)"; fi
fi
[ $fail -eq 0 ] && echo "CITE REGRESS: PASS" || echo "CITE REGRESS: FAIL"; exit $fail
