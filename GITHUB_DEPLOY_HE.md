# מדריך העלאה ופרסום ל-GitHub Pages + GitHub Releases

המאגר המקומי מפוצל לשני רכיבים נקיים כדי לעמוד במגבלת ה-`1 GB` של **GitHub Pages** ובלי לוותר על אף קובץ PDF מקורי:

1. **`site/` (~195 MB — נכנס ל-Git ול-GitHub Pages):**
   * האתר המלא בעברית (`RTL`), תמונות **Nano Banana** (`.webp`), פסק הדין המדומה (`הכרעת דין`, `גזר דין`, `פסק דין מאוחד`), מבט השוואתי כפול (הרכב השופטים מול בוחן אובייקטיבי), 4 הסינתזות הראייתיות, דו"ח החוסרים, הקטלוג וכל **784 קבצי הטקסט המחולצים** לקריאה וחיפוש בדפדפן.
2. **`releases_staging/` (`1.19 GB` — מועלה ל-GitHub Releases ולא נכנס ל-Git):**
   * כל **784 קבצי ה-PDF הרשמיים המקוריים** מסודרים ב-6 חבילות Release (הקובץ הגדול ביותר הוא `21.61 MB`, הרבה מתחת למגבלת ה-`2 GB` של Releases).

---

## הרצה מקומית (תצוגה מקדימה מלאה כולל הורדת PDF)

```powershell
python d:\netanyahu_trails\scripts\serve_local.py --port 8765
```
לאחר מכן פותחים בדפדפן את הכתובת: `http://127.0.0.1:8765`

---

## פרסום אוטומטי ל-GitHub שלך בפקודה אחת

1. ודא שהתחברת פעם אחת ל-GitHub CLI:
   ```powershell
   gh auth login
   ```
2. הרץ את סקריפט הפרסום עם שם המשתמש ושם המאגר שתרצה ליצור (לדוגמה `username/netanyahu-trial-archive`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File d:\netanyahu_trails\scripts\publish_to_github.ps1 -Repo "USERNAME/netanyahu-trial-archive"
   ```

הסקריפט יבצע אוטומטית:
- עדכון [site/js/config.js](site/js/config.js) לכתובת המאגר שלך (קישורי ההורדה של ה-PDF יופנו ישירות אל `https://github.com/USERNAME/netanyahu-trial-archive/releases/download/...`).
- בדיקת שלמות מול `verify_final_deliverables.py`.
- דחיפת קבצי האתר והסינתזות (כ-`~220 MB`) לענף `main` והפעלת ה-Workflow של GitHub Pages ([.github/workflows/deploy-pages.yml](.github/workflows/deploy-pages.yml)).
- יצירת 6 ה-Releases והעלאת כל 784 קבצי ה-PDF במנות עם ניסיונות חוזרים אוטומטיים.
