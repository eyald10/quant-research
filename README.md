# quant-research

סביבת מחקר חינמית לבדיקת אסטרטגיות מסחר, ומסלול צל (Paper Trading) אוטומטי.

## מבנה

```
research/engine.py               מנוע המחקר: נתונים, Backtest, השוואה ל-Buy & Hold, In/Out-of-sample, סריקת פרמטרים
research_template.ipynb          תבנית Colab - עותק אחד לכל ניסוי
strategies/strategy_one_xlk.py   אסטרטגיה #1 (XLK, SMA-250 + Volatility targeting)
paper_bot/strategy_one_bot.py    בוט Paper ב-Alpaca לאסטרטגיה #1
.github/workflows/               הרצה אוטומטית של הבוט כל יום מסחר
logs/strategy_one_log.csv        יומן מסלול הצל (מתעדכן אוטומטית)
experiments.csv                  יומן כל הניסויים (נוצר מהמחברת)
```

העיקרון: האסטרטגיה כתובה פעם אחת ב-`strategies/`, וגם ה-Backtest וגם הבוט משתמשים באותה פונקציה. כך המחקר והמסחר החי לא מתפצלים.

## הקמה חד-פעמית

### 1. GitHub
1. צור ריפו חדש בשם `quant-research`. **ציבורי** מומלץ: GitHub Actions ללא הגבלת דקות, ו-Colab יכול לשכפל בלי טוקן. אין בקוד שום מפתח או סוד.
2. העלה את כל הקבצים (Add file → Upload files, כולל התיקייה `.github`).

### 2. Alpaca Paper
1. הירשם ב-https://app.alpaca.markets עם מייל, וודא שאתה במצב **Paper**.
2. בדשבורד, תחת API Keys, צור מפתחות Paper.
3. בריפו: Settings → Secrets and variables → Actions → New repository secret. צור שניים:
   - `APCA_API_KEY_ID`
   - `APCA_API_SECRET_KEY`
4. ב-Alpaca אפשר להגדיר את יתרת חשבון ה-Paper ל-‎$100,000 כדי שיתאים ל-Backtest.

### 3. בדיקה ראשונה של הבוט
בריפו: Actions → "Strategy 1 - XLK paper shadow track" → Run workflow → mode = `dry-run`.
זה מחשב ורושם ללוג בלי לשלוח פקודה. אם הכול תקין, מכאן הוא ירוץ לבד כל יום מסחר.

## עבודה שוטפת

**מחקר:** פתח את `research_template.ipynb` ב-Colab (https://colab.research.google.com → GitHub → eyald10/quant-research), שמור עותק בשם האסטרטגיה, והחלף את פונקציית האסטרטגיה בשלב 2.

**מסלול צל:** הלוג `logs/strategy_one_log.csv` מתעדכן אחרי כל יום מסחר. את הפוזיציה ושווי התיק רואים גם בדשבורד של Alpaca.

## איך הבוט עובד
- GitHub מפעיל אותו פעמיים בערב (19:25 ו-20:25 UTC). הוא פועל רק כשנשארו 12 עד 50 דקות לסגירה, וכך מכוסים גם שעון קיץ וגם שעון חורף.
- הוא משתמש במחירי סגירה עד אתמול, בדיוק כמו ה-Backtest וכמו QuantConnect.
- הוא שולח פקודת Market-On-Close, ומדלג על שינויים קטנים מ-5% מההון.
- `paper=True` קבוע בקוד: הבוט לא יכול לגעת בחשבון אמיתי.

## הערות
- **נתונים:** המחקר משתמש ב-yfinance (חינמי, לא רשמי, לפעמים נחסם זמנית; פשוט מריצים שוב). הבוט משתמש בנתוני IEX החינמיים של Alpaca. מחירי סגירה של IEX יכולים להיות שונים במעט מהסגירה הרשמית.
- **GitHub cron** יכול להתעכב בכמה דקות ביום עמוס. אם עיכוב גורם לפספוס, הבוט פשוט יפעל למחרת.
- **רישיון vectorbt:** חינמי לשימוש, אבל אסור למכור מוצר שהוא בעיקר הספרייה הזו.
