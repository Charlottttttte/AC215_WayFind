# WayFind datasets

| File | Rows | Purpose |
| --- | ---: | --- |
| `scraped_sheet1.csv` | 37 | Existing application snapshot, covering selected offerings from Fall 2025 through Spring 2027 |
| `courses.csv` | 136 | All 37 original offerings plus 99 historical offerings supported by evaluation reports |
| `course_evaluations.csv` | 102 | Course-level aggregate evaluation records for the 99 historical offerings |
| `instructor_evaluations.csv` | 138 | Instructor-level aggregate evaluation records; 136 include an overall rating |

The three expanded files were supplied on 2026-10-25. Their semicolon separators
were converted to standard comma-separated CSV, preserving every field value,
column, and row order. The evaluation files intentionally use the supplied reduced
schema; no omitted metadata columns were restored.

## Coverage and joins

Historical offerings cover Fall 2019, Fall 2020, Spring/Fall 2021, Spring/Fall 2022,
and Spring 2023. Fall 2023 contains one additional CS 121 report. These are selected
offerings, not a complete historical catalog; this expansion contains no Spring
2020 or 2024 evaluations. The original 2025–2027 course rows do not establish that
evaluations exist for those terms.

Join an evaluation to its historical offering using `course_key` (catalog code
plus term). `evaluation_id` identifies an aggregate record, not a student.
Historical CS numbers are retained, so matching to modern course numbers requires
an explicit course-number crosswalk; do not infer equivalence from a similar title.

Course and instructor ratings are different sections of the same reports. Course
statistics repeated across co-instructor reports are deduplicated where identical.
Three offerings have distinct course summaries across reports; those variants
remain separate. Do not sum report response counts across either table or treat
the 240 evaluation rows as independent student reviews.

## Rating columns

All rating columns use a 1–5 scale. For quality ratings, 1 is unsatisfactory and 5
is excellent. `recommend_rating` runs from definitely not recommend (1) to
recommend with enthusiasm (5). `workload_hours_per_week` is hours outside class.
Blank ratings mean unavailable, not zero.

| Column | Course evaluations | Instructor evaluations |
| --- | --- | --- |
| `overall_rating` | Overall course quality | Overall quality of the named instructor |
| `feedback_rating` | Feedback received on work across the course | Usefulness of the named instructor's feedback on assignments |
| Other ratings | `materials_rating`, `assignments_rating`, `section_rating`, `recommend_rating` | `lectures_rating`, `accessibility_rating`, `enthusiasm_rating`, `encouragement_rating`, `returning_rating` |

`returning_rating` measures timely return of assignments. The two
`feedback_rating` columns are separate survey questions and need not match.
`report_instructors` may list multiple instructors in the course table; instructor
names are retained as reported, often as surnames. `report_responses` is the
report-wide count, not the number answering every question. `retrieved_at` is the
collection date; `term` identifies when the course was offered.

## Sources and limitations

`source_urls` and `source_record_ids` retain the source references. Most records
come from the public [QGuide+ mirror](https://www.qguideplus.com/), rather than an
authenticated download of Harvard's Q Guide. The 2023 CS 121 record comes from an
[instructor-published report](https://cs121.boazbarak.org/fall_2023_student_eval.pdf).
Selected CS 121 ratings from 2019 and 2022 were also checked against published
reports; the remainder have not been independently verified against Harvard's
underlying reports. The 2019 CS 121 mirror reports a response percentage of 85,
while the PDF displays 86; both give 159 responses out of 185. The supplied value
is preserved.

New historical offerings have blank credits, schedules, degree eligibility, and
other unavailable catalog fields. Their descriptions explicitly summarize
offering evidence; they are not reconstructed historical catalog descriptions.
See `missing_or_uncertain_fields` in `courses.csv`.

## Application usage

The existing application continues to read `scraped_sheet1.csv`. These additions
make the expanded datasets available for integration and analysis; they do not
change the running app's input or rebuild its index. The current loader does not
join evaluation tables or reconcile old/new course numbers, so those steps are
needed before using the expansion in recommendations. The optional live collector
also defaults to 50 rows; supply an appropriate `--max-rows` value if processing
the full 136-row course file through that script.
