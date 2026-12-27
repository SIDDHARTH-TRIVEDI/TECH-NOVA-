# SENTINEL CORE poster, Tech Innovexa Expo 2027

| File | Use |
|---|---|
| `SENTINEL_CORE_A1_Poster.pdf` | **Best for printing.** A1 portrait, 594 × 841 mm. The text and diagrams stay sharp at any size. |
| `SENTINEL_CORE_A1_Poster_HighRes.pdf` | The same poster as a 450 dpi picture. Use it when a form asks for a 20 to 30 MB file. |
| `SENTINEL_CORE_Poster_Preview.png` | A preview for screens and messages |
| `poster.html` | The editable source |
| `build.mjs` | Makes both PDFs and the preview from `poster.html` |
| `assets/` | Logos and screenshots |

## Edit and build again

You need Google Chrome, Node.js and the font Times New Roman (part of Windows and macOS).

1. Install the tools once: `cd frontend`, then `npm ci`.
2. Change the text in `poster.html` with any text editor. Open the file in Chrome to see the result.
3. Run this in the project folder: `node Tech_Innovexa_Expo_2027_Poster/build.mjs`

The script lists every section with too much text. Shorten that text. The sections share the free space of their column automatically. To see how much space is left, set `VERBOSE=1`.

To change a logo or screenshot, replace the file in `assets/` and keep its name.

## Print

- Choose A1, **actual size (100%)**, full colour.
- The background is white, so no bleed is needed. The frame starts 4 mm from the edge of the paper. Ask the print shop not to trim or enlarge the page.
- Ask for a small test print first.

## Where the content comes from

**Results**, measured on 26 December 2026 on one laptop (Intel Core i5-13450HX) with Docker:

- 180 backend tests, 15 website tests and 15 browser flows passed. The poster names the 180 backend tests. They use demo data.
- 120 changed copies (one byte, a number, an added line; 40 each) were all detected. All 40 exact copies passed.
- 32 files (8 each of 1, 10, 25 and 50 MB) were registered and verified. The times include the upload on the same computer. The median time from registration to confirmation on Hyperledger Besu was 3.6 seconds, and the longest was 4.1 seconds.
- These are results of a prototype with one user at a time. They are not a measure of detection accuracy on real attacks.

The chart shows the median of 8 files for each size.

**Screenshots** come from the real application in demo mode. The incidents, people and organizations in them are fictional.

**Logos** come from the organizer's `Sample Poster.pptx`.

**Design:** the white background, light blue header, Times New Roman, colours, borders and section order come from the organizer's template. The template is 910 × 1210 mm, so its sizes are scaled to 65% for A1: title 96 becomes 63 points, headings 80 become 52, and authors 60 become 39. The body text, captions and references are 60 in the template and 39 points here. Only labels inside figures are smaller. If the text gets longer, shorten it instead of making it smaller.

**Licences:** Lucide icons (ISC), map boundaries by DataMeet (CC BY 4.0).
