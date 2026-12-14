# Akshaya's MS5 blog/video contribution

## Blog draft — frontend/API section

Use this section within the team's 600–800-word article. Pair it with a current
real-search screenshot. Public deployment claims belong after hosted verification.

WayFind turns a student's interests into course suggestions they can inspect.
Students enter a topic and can add their background and direction as optional
search context. The interface sends this information to our course-search API,
then displays the returned courses with their institutions, supporting text and
original sources. Students can save courses to a shortlist during their session.

We also make the limits visible. A recommendation is not formal degree approval.
Missing approval or scheduling information stays clearly marked, and students
are asked to confirm decisions with their advisor. If search fails, the app
shows an error, keeps the student's input and shortlist, and offers a retry.

For our final integration, we added checks that compare the running model and
dataset versions with search responses. Automated browser tests cover desktop
and mobile use, source links, saved courses and recovery from an interrupted
request. This helps us catch broken connections before students use the app.

## Video script — approximately 90 seconds with pauses

Show the real app and screen actions below. Narrate at a natural pace. Do not
claim cloud deployment while displaying a local test; use the verified public
origin for the final recording. Public desktop/mobile clips are available in
`evidence/public-20261213/`; the new readiness routes still await deployment.

**0–20 seconds — profile**

“My part connects the frontend to our course-search API. A student enters their
interests and can add their background and direction. Here, I’m exploring
financial econometrics and time series. By default, we search the interests
directly. The checkbox lets us include the other profile information as context.”

**20–45 seconds — recommendations and sources**

“The frontend sends the request to the API, which retrieves and ranks courses.
These cards show the actual response, including each course’s institution,
supporting text and original source. The displayed dataset and model versions
help us check what produced these results. Students can inspect the evidence
instead of relying on an unexplained recommendation.”

**45–65 seconds — metadata and shortlist**

“Approval and syllabus details appear when we have evidence. When information
is missing, we keep it marked as unknown. A recommendation does not mean the
course is approved for a student’s degree. The student still needs advisor
confirmation. They can save a course here for this session.”

**65–90 seconds — reliability**

“We test this flow on desktop and mobile, from submitting a profile to seeing
matching course cards and saving them. We also test invalid inputs and failed
requests. If a search fails, the interface clears old results, keeps the profile
and shortlist, and offers a retry. Our deployment checks also confirm that the
API is ready and serving the expected model and dataset.”

## Recording checklist

- Use the real API with synthetic preview unchecked. Capture the public URL
  only after release-pinned hosted tests pass.
- Show profile → search → supporting text/source → uncertainty → saved course.
- Do not display credentials, cloud terminals, invented approval decisions or
  a claim that every returned course is relevant.
- Give Ming the clip and script. Ming owns the combined MP4/edit, problem,
  architecture, challenges and complete six-minute timing.
