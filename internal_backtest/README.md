# ארכיון מחקר ואימות מתודולוגי (`internal_backtest/`)

תיקייה זו מרכזת את מלוא חומרי הבחינה האמפיריים, הקורפוסים הגולמיים, מניפסטי הנעילה הקריפטוגרפיים (`SHA-256`), תחזיות המודל העיוורות, פסקי האמת החתומים ודוחות הניתוח ששימשו לאימות מתודולוגיית החיזוי של ארכיון משפט נתניהו.

> הערת שלמות קבצים: הקובץ [`.gitattributes`](./.gitattributes) מגדיר `* -text` כדי לשמור על בייטים זהים בכל מערכת הפעלה, כך שחתימות ה-`SHA-256` במניפסטים הנעולים יאומתו ללא סטייה.

## ארבעת שלבי המחקר והקישור לעמודי האתר

1. **סבבים 1-2 (`N = 6` תיקי עבר עיוורים, `case_A` עד `case_F`):**  
   בדיקה השוואתית עיוורת בין בוחן אובייקטיבי טהור (`Track B`) לבין סימולציית מותב הנשענת גם על שאלות והערות השופט באולם (`Track A1`).  
   דוח: [METHODOLOGY_BACKTEST_REPORT.md](./METHODOLOGY_BACKTEST_REPORT.md) | עמוד מסכם באתר: [methodology-validation.html](../site/methodology-validation.html)

2. **סבב 3 (`פיילוט שכבה 3`, תיקים `case_G`, `case_H`, `case_I`):**  
   הרחבת הניסוי לבדיקת הוספת היכרות מוקדמת עם פסיקות עבר של השופט (`Track A2`) בשני תיקים פליליים ובתיק ביקורת אזרחי (`ת"א 12259-02-18`).  
   דוח: [JUDGE_PROFILE_PILOT_REPORT.md](./JUDGE_PROFILE_PILOT_REPORT.md)

3. **שלב א' (`ניסוי Ablation תלת-זרועי` + תיק `case_J` הפרוספקטיבי):**  
   הפרדה מבוקרת בין שלוש זרועות (`A1` ללא פרופיל, `A2_doctrinal` הנמקות ודוקטרינות בלבד ללא נתוני בסיס, ו-`A2_stat` הכוללת שיעורי הרשעה/דחייה אישיים) על פני `5` תיקים פליליים (`12` תתי-אישומים), תיק הביקורת האזרחי (`5` תתי-יחידות) ו-`4` גזרי דין מאומתים. הניסוי ביסס אימוץ של `A2_doctrinal` בלבד וזיהה את הסיכון בהטיית שיעור הבסיס (`Base-Rate Fallacy`).  
   דוח: [STAGE_A_3ARM_ABLATION_REPORT.md](./STAGE_A_3ARM_ABLATION_REPORT.md) | עמוד מסכם באתר: [methodology-stage-a.html](../site/methodology-stage-a.html)

4. **שלב ב' (`מיפוי דוקטרינרי של הרכב ת"פ 67104-01-20`):**  
   ניתוח `50` פסיקות קודמות מאומתות של שלושת שופטי ההרכב היושב בדין במחוזי ירושלים (כב' השופטת רבקה פרידמן-פלדמן אב"ד, כב' השופט משה בר-עם וכב' השופט עודד שחם) בסינון אנטי-מעגלי ותוך הצלבת `56` ציטוטים מילוליים בטריאדה ראייתית מול תיקי `4000`, `1000`, `2000` וענישה/קלון מותנית.  
   דוח: [STAGE_B_NETANYAHU_DOCTRINAL_REPORT.md](./STAGE_B_NETANYAHU_DOCTRINAL_REPORT.md) | עמוד מסכם באתר: [methodology-stage-b.html](../site/methodology-stage-b.html)

## מבנה התיקיות והקבצים

- `cases/` - תיקיות קלט עיוורות ואנונימיות לפי תיק ולפי זרוע (`blind_inputs/`, `blind_inputs_base/`, `blind_inputs_profile/`, `blind_inputs_doctrinal/`, `blind_inputs_stat/`).
- `simulated_verdicts/` - תחזיות עיוורות נעולות שנכתבו לפני פתיחת פסקי האמת.
- `sealed_ground_truth/` - פסקי הדין, גזרי הדין ופסקי הערעור שנשלפו רק לאחר נעילת המניפסטים, לצד [PROVENANCE.md](./sealed_ground_truth/PROVENANCE.md) ו-[PROVENANCE_STAGE_A.md](./sealed_ground_truth/PROVENANCE_STAGE_A.md).
- `.raw_pre_verdict_cache/` ו-`.raw_judge_history_cache/` - מטמון מסמכים גולמי מ`giluy-naot.org.il` (טרום-הכרעה ופסיקות קודמות לפי תאריכי חיתוך).
- `blind_lock_manifest*.json` ו-`*_metrics.json` - חתימות `SHA-256` טרום-חשיפה וטבלאות הכיול המחושבות.
- `stage_b_netanyahu_doctrinal/` - קורפוס שלב ב' (`.raw_panel_corpus/`), מניפסט הייחוס [panel_corpus_manifest.json](./stage_b_netanyahu_doctrinal/panel_corpus_manifest.json), מטריצת הטריאדות [stage_b_doctrinal_matrix.json](./stage_b_netanyahu_doctrinal/stage_b_doctrinal_matrix.json) ומאמת השלמות [verify_stage_b_deliverables.py](./stage_b_netanyahu_doctrinal/verify_stage_b_deliverables.py).

## פקודות אימות לשלמות הארכיון (לקריאה בלבד)

אימות ממצאי שלב ב', הציטוטים המילוליים ואי-מעגליות הקורפוס:

```powershell
python internal_backtest/stage_b_netanyahu_doctrinal/verify_stage_b_deliverables.py
```

אימות כל ארבעת המניפסטים הקריפטוגרפיים וחתימות הקלט והתחזיות של סבבים 1-3 ושלב א':

```powershell
python -c "from internal_backtest.compute_stage_a_3arm_metrics import verify_all_four_locks; r=verify_all_four_locks(); print('STAGE_A_LOCKS:', r['all_integrity_passed']); assert r['all_integrity_passed'] is True"
```
