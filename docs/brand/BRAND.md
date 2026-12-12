# CamJr and Edtonic: brand manual (v1, 12 Dec 2026)

Edtonic is the company. CamJr is the first product (the learner app for the year before IGCSE, Cambridge Lower Secondary). CamJr Studio is the content tool. This manual covers the logo, icon, colour, type and how to use them. All files are in `docs/brand/assets/`.

## 1. The idea

Bold then light. The first syllable is heavy and the rest is light or coloured, so the name has a clear stress and a family look.

- **Edtonic**: "Ed" bold, "tonic" light. One colour (navy).
- **CamJr**: "Cam" bold navy, "Jr" bold teal. The colour does the split, not the weight, so "Jr" stays readable when small.
- **Teal means CamJr.** Navy is the shared base. Edtonic never uses teal.

## 2. Logo files

| File | Use |
|---|---|
| `camjr-wordmark.svg` / `.png` | Default, on white or light backgrounds |
| `camjr-wordmark-reversed.svg` / `.png` | On dark backgrounds (white "Cam", light teal "Jr") |
| `camjr-wordmark-mono-navy.svg` | One colour on light: receipts, print, stamps |
| `camjr-wordmark-mono-white.svg` | One colour on dark or on a photo |
| `camjr-lockup.svg` / `.png` | CamJr with "by Edtonic" beneath. Website header, emails, About |
| `camjr-lockup-reversed.svg` | Lockup on dark |
| `edtonic-wordmark.svg`, `-reversed.svg` | The company name alone (legal pages, footer) |
| `camjr-icon.svg`, `camjr-icon-1024.png` | App icon, source |
| `favicon.svg`, `favicon.ico` | Browser tab |

The wordmarks are drawn from Poppins (Bold and Light, SIL Open Font License) converted to outlines. Do not retype them in a font.

**Clear space:** keep the height of the "C" free on every side.
**Smallest size:** wordmark 90 px wide on screen (20 mm in print). Below that use the icon.
**Do not:** stretch, recolour, add a shadow or outline, put the logo on a busy photo, change the teal, or use the light teal "Jr" on white.

## 3. App icon

A deep-teal rounded square, a white "C" and a yellow dot in the opening of the C. The dot is the "aha" moment. The yellow is the same highlighter yellow the app already uses.

- Corner radius is 22.5% of the side.
- Windows icon `packaging/icon.ico` holds 16, 24, 32, 48, 64, 128 and 256 px, each drawn from the SVG (not scaled down from one image).
- `app/data/icon.png` and `packaging/icon.png` are the 256 px version.
- The same icon is used for CamJr and CamJr Studio.

## 4. Colour

| Name | Hex | Use | Contrast |
|---|---|---|---|
| Navy | `#14305C` | Logo, headings on light | 13.1:1 on white |
| Teal | `#2E9C94` | Logo "Jr" on light, large shapes | 3.3:1 on white: logo only, never for text |
| Deep teal | `#1B7A74` | App icon, teal text and buttons on light | 5.1:1 on white |
| Light teal | `#4FC3B8` | "Jr" on dark | 8.9:1 on `#0B1020` |
| Highlighter yellow | `#FFD95A` | The icon's dot. In the app it is the highlighter and the main button | Navy on it 9.5:1 |
| Mist | `#EEF4F7` | Brand backgrounds outside the app | Navy on it 11.8:1 |
| Slate | `#5B6577` | Secondary text on white | 5.9:1 |

**Inside the app** the existing theme stays as it is: dark (`--bg-app #090e1a`, accent `#63a4ff`) and sepia light (`--bg-app #f0e4cc`). Brand colours appear there only in the logo and icon. They are available as `--brand-navy`, `--brand-teal`, `--brand-teal-light` and `--brand-teal-deep` in `app/web/styles.css`.

**Keep teal out of subject-coded screens.** Science is green (`--subj-sci`) and is close in hue to teal. Maths and English keep their own colours.

**On dark** use the reversed wordmark. The navy wordmark has only 1.4:1 against the dark background and disappears.

**On the sepia light theme** the navy wordmark works as is. Use deep teal for any teal text.

## 5. Type

- **Logo:** Poppins Bold and Light, as outlines only.
- **App interface:** Inter (headings and body) and Instrument Serif for display lines. Already bundled in `app/web/fonts`.
- **Website and documents:** Poppins for headings, Inter for body.

Do not use Poppins inside the app screens. It is only for the logo, website and printed material.

## 6. Voice

Plain and calm. Short sentences. Talk to a 13-year-old and a parent in the same words. No exclamation marks in interface text. No claim that the product is official, approved or endorsed by anyone.

## 7. Names and legal care

- Always **CamJr** (capital C, capital J, lower-case r), **CamJr Studio**, **Edtonic**. Never "CamJR", "Cam Jr" or "Camjr".
- Say what the syllabus is in words: "for Cambridge Lower Secondary". Never put Cambridge, IGCSE or any university crest, shield or book in the logo or icon. Cambridge and IGCSE are marks of Cambridge University Press & Assessment, and nothing here implies endorsement.
- The names and personal name used before the rename must not appear in any file, screen, receipt or page.

## 8. Where it is used in the app

| Place | What | File |
|---|---|---|
| Opening screen | Icon + two-colour wordmark | `app/ui/splash.py` |
| Sidebar (new screens) | Icon | `app/web/app.js`, `.mark` in `styles.css` |
| Sidebar (older Qt windows) | Icon image | `app/ui/main_window.py` |
| Window and taskbar | Icon | `app/main.py`, `app/data/icon.png` |
| Installer, shortcuts, exe | Icon | `packaging/icon.ico` |

## 9. Still to do outside this repository

- Website (edtonic.com on Cloudflare Pages): use the lockup in the header and `favicon.svg` / `favicon.ico`.
- Google sign-in screen: upload `camjr-icon-1024.png` (resized to 120 px by Google) as the app logo in the OAuth branding page.
- Email signature and social profile pictures: the icon.
- A proper dark and light "brand" set for the website and printed material, if wanted.

## 10. Changing the logo

The assets are generated by a script from the Poppins font files. If the logo changes, regenerate all files together so the icon, the wordmarks and the favicon never drift apart, and bump the version.
