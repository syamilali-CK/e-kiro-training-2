# Requirements Document

## Introduction

This spec covers the first step of POC use case UC-01 in the e-Faraid Inheritance Module: users log in, and applicants register an inheritance case. It delivers authentication with role-based redirects, session persistence, account lockout, case registration (draft and submit), the applicant's case list, a read-only officer work queue, and the Docker Compose development environment that runs the whole stack.

Document upload, AI extraction, officer validation, faraid calculation, investigation reports, estate distribution, self sign-up, password reset, social login and production deployment are out of scope.

All data in code, fixtures, tests, logs and docs is fictional.

## Glossary

- **e-Faraid**: The web application made of the Frontend and the Backend.
- **Frontend**: The React + TypeScript single-page application served by Vite, using TanStack Router, TanStack Query and Tailwind CSS.
- **Backend**: The Python FastAPI service that exposes the API under `/api`, validates input with Pydantic and stores data in PostgreSQL through SQLAlchemy and Alembic.
- **Auth_API**: The Backend endpoints for login, logout and current-user lookup.
- **Case_API**: The Backend endpoints for creating, updating, submitting and listing cases.
- **Login_Page**: The Frontend page at `/login` that contains the email and password form.
- **Case_Form**: The Frontend form, opened from `/my-cases`, for registering a case.
- **My_Cases_Page**: The Frontend page at `/my-cases`.
- **Work_Queue_Page**: The Frontend page at `/work-queue`.
- **Admin_Page**: The placeholder Frontend page at `/admin`.
- **Route_Guard**: The Frontend logic that blocks access to non-public routes.
- **Header**: The Frontend navigation bar shown on every page after login.
- **User**: A person with an account. Each User has exactly one Role.
- **Role**: One of Applicant, Officer or Administrator.
- **Applicant**: A User who registers cases as an heir or claimant.
- **Officer**: A User who reviews and validates cases. In this spec an Officer only reads submitted cases.
- **Administrator**: A User who manages users. In this spec an Administrator only reaches the Admin_Page.
- **Session**: The authenticated state of a User, held in an HTTP-only cookie issued by the Auth_API.
- **Failed_Attempt**: A login request for an existing User that fails because the password is wrong.
- **Lockout**: The state in which the Auth_API rejects every login for a User for 15 minutes after 5 consecutive Failed_Attempts.
- **Case**: An inheritance case record holding the deceased details, the applicant's relationship, and the declared heirs.
- **Deceased**: The person whose estate the Case concerns, described by full name, IC number, date of death and state of last residence.
- **IC_Number**: A Malaysian identity card number in the format `000000-00-0000` (six digits, hyphen, two digits, hyphen, four digits).
- **Declared_Heir**: A row in a Case holding an heir's name and relationship to the Deceased.
- **Relationship**: One value from a fixed list of kinship types, such as spouse, son, daughter, father, mother, brother, sister or other.
- **Draft**: A Case with the status "Draft". A Draft has no reference number.
- **Submitted_Case**: A Case with the status "Submitted - awaiting documents".
- **Reference_Number**: A unique Case identifier in the format `EF-YYYY-NNNN`, where YYYY is the year of submission and NNNN is a zero-padded sequence number that restarts each year.
- **Seed_Script**: The Backend script that creates fictional test Users, one per Role.
- **Dev_Stack**: The Docker Compose services `db`, `backend` and `frontend`.
- **Env_File**: The `.env` file that supplies configuration as environment variables, with `.env.example` as the committed template.

## Requirements

### Requirement 1: Log in with email and password

**User Story:** As a User, I want to log in with my email and password, so that I can reach the pages for my Role.

#### Acceptance Criteria

1. THE Login_Page SHALL show an email field, a password field and a "Log in" button.
2. WHEN a User submits the Login_Page form, THE Login_Page SHALL validate both fields before sending a request.
3. IF the email field is empty or is not a valid email address, THEN THE Login_Page SHALL show an error message next to the email field and send no request.
4. IF the password field is empty, THEN THE Login_Page SHALL show an error message next to the password field and send no request.
5. WHEN the Auth_API receives a login request, THE Auth_API SHALL validate the email format and the presence of the password.
6. IF the Auth_API receives a login request that fails validation, THEN THE Auth_API SHALL respond with status 422 and an error that names each invalid field.
7. WHEN the Auth_API receives a login request with a registered email and the matching password for an account that is not in Lockout, THE Auth_API SHALL create a Session and respond with the User's name, email and Role.
8. IF the email is not registered, THEN THE Auth_API SHALL respond with status 401 and the generic message "Invalid email or password".
9. IF the email is registered and the password is wrong, THEN THE Auth_API SHALL respond with status 401 and the same generic message "Invalid email or password".
10. THE Auth_API SHALL return responses for an unregistered email and for a wrong password that are identical in status, body and message.
11. WHEN the Auth_API responds with status 401 to a login request, THE Login_Page SHALL show the returned message above the form without marking either field as the cause.
12. THE Auth_API SHALL compare the submitted password with a stored argon2 or bcrypt hash.

### Requirement 2: Lock the account after repeated failures

**User Story:** As an administrator of the system, I want accounts to lock after repeated wrong passwords, so that password guessing is slowed down.

#### Acceptance Criteria

1. WHEN a Failed_Attempt occurs, THE Auth_API SHALL increase the failed-attempt count of that User by 1.
2. WHEN the failed-attempt count of a User reaches 5, THE Auth_API SHALL set a Lockout that ends 15 minutes later.
3. WHILE a User is in Lockout, THE Auth_API SHALL reject every login request for that User with status 423, including requests with the correct password.
4. WHILE a User is in Lockout, THE Auth_API SHALL NOT create a Session for that User.
5. WHEN a login request is rejected because of Lockout, THE Auth_API SHALL include in the response the time at which the Lockout ends.
6. WHEN the Login_Page receives status 423, THE Login_Page SHALL show a message that the account is locked and when it can be tried again.
7. WHEN a User logs in successfully, THE Auth_API SHALL reset the failed-attempt count of that User to 0.
8. WHEN a login request arrives for a User whose Lockout has ended, THE Auth_API SHALL clear the Lockout and the failed-attempt count before checking the password.
9. IF the email in a login request is not registered, THEN THE Auth_API SHALL NOT create or change any failed-attempt count.

### Requirement 3: Secure session handling

**User Story:** As a User, I want my login to stay active across page refreshes without exposing my credentials, so that I do not have to log in repeatedly.

#### Acceptance Criteria

1. WHEN the Auth_API creates a Session, THE Auth_API SHALL set the Session in a cookie with the HttpOnly and SameSite=Lax attributes and the Secure attribute set from configuration.
2. THE Frontend SHALL keep no password, token or Session identifier in JavaScript-readable storage.
3. WHEN the Frontend loads or refreshes a page, THE Frontend SHALL request the current User from the Auth_API through TanStack Query and use the answer as the session state.
4. WHEN a request carries a valid Session, THE Auth_API SHALL respond to the current-user request with the User's name, email and Role.
5. IF a request to a protected endpoint carries no Session or an expired Session, THEN THE Backend SHALL respond with status 401.
6. THE Backend SHALL expire a Session after a configurable idle period.
7. WHEN a User logs out, THE Auth_API SHALL invalidate the Session on the server and clear the cookie.
8. THE Backend SHALL accept requests with a Session cookie only from the configured Frontend origin through its CORS settings.
9. THE Backend SHALL store each password only as an argon2 or bcrypt hash.
10. THE Backend SHALL NOT write any password, password hash or Session identifier to its logs.

### Requirement 4: Redirect by role and protect routes

**User Story:** As a User, I want to land on the page for my Role and be kept out of pages I may not use, so that I see only what is relevant to me.

#### Acceptance Criteria

1. WHEN an Applicant logs in successfully, THE Frontend SHALL navigate to `/my-cases`.
2. WHEN an Officer logs in successfully, THE Frontend SHALL navigate to `/work-queue`.
3. WHEN an Administrator logs in successfully, THE Frontend SHALL navigate to `/admin`.
4. THE Frontend SHALL treat `/login` as the only public route.
5. IF a visitor without a Session opens a non-public route, THEN THE Route_Guard SHALL redirect the visitor to `/login`.
6. WHILE the Frontend waits for the current-user answer, THE Route_Guard SHALL show a loading state and SHALL NOT render protected content.
7. IF a User with a Session opens `/login`, THEN THE Route_Guard SHALL redirect the User to the home page of the User's Role.
8. IF a User opens a route that belongs to a different Role, THEN THE Route_Guard SHALL redirect the User to the home page of the User's Role.
9. IF a User opens `/`, THEN THE Route_Guard SHALL redirect the User to the home page of the User's Role, or to `/login` when there is no Session.
10. WHEN a protected request returns status 401, THE Frontend SHALL clear the session state and redirect to `/login`.
11. THE Admin_Page SHALL show a placeholder message that user management is not yet available.

### Requirement 5: Show the user and log out

**User Story:** As a User, I want to see who I am logged in as and log out, so that I can confirm my identity and end my session.

#### Acceptance Criteria

1. WHILE a User has a Session, THE Header SHALL show the User's name and a "Log out" button.
2. WHEN a User selects "Log out", THE Frontend SHALL call the Auth_API logout endpoint, clear the session state and navigate to `/login`.
3. WHEN a User has logged out, THE Frontend SHALL NOT show protected pages when the User uses the browser Back button.
4. IF the logout request fails, THEN THE Frontend SHALL still clear the session state and navigate to `/login`.

### Requirement 6: Open the case registration form

**User Story:** As an Applicant, I want to start registering a case from My cases, so that I can record the death I am reporting.

#### Acceptance Criteria

1. THE My_Cases_Page SHALL show a "Register a new case" button to an Applicant.
2. WHEN an Applicant selects "Register a new case", THE My_Cases_Page SHALL open the Case_Form with empty fields.
3. THE Case_Form SHALL contain the Deceased's full name, IC_Number, date of death and state of last residence, the Applicant's Relationship to the Deceased, and a list of Declared_Heirs.
4. THE Case_Form SHALL offer the state of last residence as a choice from the 13 Malaysian states and 3 federal territories.
5. THE Case_Form SHALL offer the Relationship fields as a choice from the fixed Relationship list.
6. THE Case_Form SHALL show "Save as draft" and "Submit" buttons.
7. THE Case_Form SHALL start with one empty Declared_Heir row.

### Requirement 7: Validate case fields

**User Story:** As an Applicant, I want clear errors next to the fields I filled in wrongly, so that I can correct them quickly.

#### Acceptance Criteria

1. IF the Deceased's full name is empty or longer than 200 characters when the Applicant submits, THEN THE Case_Form SHALL show an error next to that field.
2. IF the IC_Number does not match the format `000000-00-0000`, THEN THE Case_Form SHALL show an error next to the IC_Number field.
3. IF the date of death is empty, is not a valid date or is later than today, THEN THE Case_Form SHALL show an error next to the date of death field.
4. IF no state of last residence is chosen, THEN THE Case_Form SHALL show an error next to that field.
5. IF no Relationship of the Applicant to the Deceased is chosen, THEN THE Case_Form SHALL show an error next to that field.
6. IF a Declared_Heir row has an empty name, a name longer than 200 characters or no Relationship, THEN THE Case_Form SHALL show an error next to the invalid field of that row.
7. IF the Case_Form has no Declared_Heir rows when the Applicant submits, THEN THE Case_Form SHALL show an error that at least one heir is required.
8. WHEN the Case_API receives a create, update or submit request, THE Case_API SHALL apply the same rules as requirements 7.1 to 7.7 and compare the date of death with today's date on the server.
9. IF the Case_API receives a request that fails validation, THEN THE Case_API SHALL respond with status 422 and an error that names each invalid field, including the row index for Declared_Heir fields, and SHALL NOT create or change a Case.
10. IF the Applicant saves a Draft, THEN THE Case_API SHALL require only the fields that are filled in to be valid, and SHALL require the Deceased's full name to be present.
11. THE Case_API SHALL accept the Case_Form fields only in the lengths and formats defined in this requirement and SHALL reject unknown fields.

### Requirement 8: Manage declared heirs

**User Story:** As an Applicant, I want to add and remove heirs in the form, so that I can declare everyone who may inherit.

#### Acceptance Criteria

1. WHEN an Applicant selects "Add heir", THE Case_Form SHALL append an empty Declared_Heir row.
2. WHEN an Applicant selects "Remove" on a Declared_Heir row, THE Case_Form SHALL delete that row and keep the other rows and their values.
3. THE Case_Form SHALL allow an Applicant to remove the only remaining Declared_Heir row while saving a Draft.
4. THE Case_API SHALL accept at most 50 Declared_Heirs in one Case.
5. IF the Case_API receives a Case with more than 50 Declared_Heirs, THEN THE Case_API SHALL respond with status 422.

### Requirement 9: Save a draft

**User Story:** As an Applicant, I want to save my work without submitting it, so that I can finish the case later.

#### Acceptance Criteria

1. WHEN an Applicant selects "Save as draft" with valid draft content, THE Case_API SHALL store the Case with the status "Draft", the Applicant as its creator and the creation time.
2. WHEN a Draft is saved, THE Case_API SHALL NOT assign a Reference_Number.
3. WHEN a Draft is saved, THE My_Cases_Page SHALL show the Draft in the case list and close the Case_Form.
4. WHEN an Applicant opens a Draft from the list, THE My_Cases_Page SHALL open the Case_Form filled with the stored values.
5. WHEN an Applicant saves changes to a Draft, THE Case_API SHALL update the Draft and record the update time.
6. IF an Applicant tries to change a Case that is not a Draft, THEN THE Case_API SHALL respond with status 409 and leave the Case unchanged.

### Requirement 10: Submit a case

**User Story:** As an Applicant, I want to submit my case and receive a reference number, so that I can track it and add documents later.

#### Acceptance Criteria

1. WHEN an Applicant selects "Submit" and every field is valid, THE Case_API SHALL store the Case with the status "Submitted - awaiting documents".
2. WHEN a Case is submitted, THE Case_API SHALL assign a Reference_Number that is unique across all Cases.
3. WHEN a Case is submitted, THE Case_API SHALL record the submission time.
4. WHEN two Cases are submitted in the same year, THE Case_API SHALL give them different sequence numbers, including when the requests arrive at the same time.
5. WHEN a Case is submitted, THE Case_Form SHALL close and show the Reference_Number and the status to the Applicant.
6. WHEN an Applicant submits a Draft, THE Case_API SHALL keep the Draft's identity and apply the same validation as for a new submission.
7. IF an Applicant submits a Case that is not a Draft or a new Case, THEN THE Case_API SHALL respond with status 409 and leave the Case unchanged.
8. IF the Case_API fails to store a submitted Case, THEN THE Case_API SHALL NOT consume a Reference_Number sequence value that is later reused for a different Case.

### Requirement 11: Record case creation

**User Story:** As an Officer, I want to know who created each case and when, so that cases can be traced to a person.

#### Acceptance Criteria

1. WHEN the Case_API creates a Case, THE Case_API SHALL record the User who created it and the creation time in UTC.
2. THE Case_API SHALL take the creating User from the Session and SHALL ignore any creator value in the request body.
3. THE Case_API SHALL NOT allow the creator or creation time of a Case to change after creation.

### Requirement 12: List an Applicant's own cases

**User Story:** As an Applicant, I want to see my cases and their status, so that I know where each one stands.

#### Acceptance Criteria

1. WHEN an Applicant opens the My_Cases_Page, THE Case_API SHALL return only the Cases created by that Applicant.
2. THE My_Cases_Page SHALL show for each Case its Reference_Number, the Deceased's full name, the status and the date.
3. WHERE a Case is a Draft, THE My_Cases_Page SHALL show a dash in place of the Reference_Number.
4. THE My_Cases_Page SHALL list the newest Case first.
5. WHILE an Applicant has no Cases, THE My_Cases_Page SHALL show a message that no cases exist yet.
6. WHEN an Applicant refreshes the page after saving or submitting a Case, THE My_Cases_Page SHALL still list that Case.
7. IF an Applicant requests a Case that was created by another User, THEN THE Case_API SHALL respond with status 404.
8. IF a User who is not an Applicant calls an Applicant-only Case_API endpoint, THEN THE Case_API SHALL respond with status 403.
9. THE Case_API SHALL show only the last four digits of an IC_Number in list responses and in logs.

### Requirement 13: Officer work queue

**User Story:** As an Officer, I want to see submitted cases, so that I know which cases await review.

#### Acceptance Criteria

1. WHEN an Officer opens the Work_Queue_Page, THE Case_API SHALL return all Submitted_Cases from all Applicants.
2. THE Work_Queue_Page SHALL show for each Case its Reference_Number, the Deceased's full name, the applicant's name, the status and the submission date.
3. THE Work_Queue_Page SHALL provide no control that changes a Case.
4. THE Case_API SHALL NOT return Drafts to an Officer.
5. IF a User who is not an Officer calls an Officer-only Case_API endpoint, THEN THE Case_API SHALL respond with status 403.
6. WHILE no Submitted_Case exists, THE Work_Queue_Page SHALL show a message that the queue is empty.
7. THE Work_Queue_Page SHALL list the Cases with the oldest submission first.

### Requirement 14: Seed test users

**User Story:** As a developer, I want test accounts for each role, so that I can try every flow without sign-up.

#### Acceptance Criteria

1. WHEN the Seed_Script runs, THE Seed_Script SHALL create at least one User for each Role.
2. WHEN the Seed_Script runs, THE Seed_Script SHALL also create a second Applicant so that case ownership can be tested.
3. THE Seed_Script SHALL use fictional names and email addresses that end in `@example.test` or `@example.com`.
4. THE Seed_Script SHALL read the seed passwords from environment variables and store them only as hashes.
5. WHEN the Seed_Script runs a second time, THE Seed_Script SHALL create no duplicate Users and SHALL NOT change existing Users.
6. THE Seed_Script SHALL NOT print passwords.
7. THE e-Faraid SHALL provide no endpoint or page for account self sign-up.

### Requirement 15: Docker Compose development environment

**User Story:** As a developer, I want one command to start the full stack, so that I can work on a laptop, in a Codespace or on a Linux server.

#### Acceptance Criteria

1. THE Dev_Stack SHALL add a `backend` service and a `frontend` service to the existing `docker-compose.yml` and keep the existing `db` service unchanged.
2. WHEN `docker compose up -d` runs, THE Dev_Stack SHALL start `db`, `backend` and `frontend`.
3. THE backend service SHALL wait until the `db` service reports healthy before it starts.
4. WHEN the backend service starts, THE backend service SHALL run Alembic migrations to the latest revision before it serves requests.
5. THE backend service SHALL run uvicorn with reload enabled and mount the source code so that edits reload the server.
6. THE frontend service SHALL run the Vite dev server with hot reload and listen on `0.0.0.0`.
7. THE backend service and the frontend service SHALL each define a healthcheck, and `docker compose ps` SHALL report all three services as healthy within 2 minutes of start on a machine with the images already built.
8. THE Dev_Stack SHALL publish only port 5173 of the frontend service to the host browser, and SHALL NOT publish the backend port 8000 to the host.
9. THE Frontend SHALL call the API with relative `/api` paths, and THE Vite dev server SHALL proxy `/api` to `http://backend:8000`.
10. WHERE the application is opened through GitHub Codespaces, THE Vite dev server SHALL accept requests whose host ends in `.app.github.dev`.
11. WHEN a service port is added or changed, THE Dev_Stack SHALL update `docker-compose.yml` and `forwardPorts` in `.devcontainer/devcontainer.json` in the same change.
12. THE Dev_Stack SHALL read all configuration from the Env_File through environment variables.
13. THE `.env.example` file SHALL list every new variable with a fictional value and a comment, including the database URL parts, the session secret, the allowed Frontend origin, the session idle period, the cookie Secure flag and the seed passwords.
14. THE repository SHALL keep `.env` out of version control.
15. IF a required environment variable is unset, THEN THE backend service SHALL stop at start with an error message that names the variable.
16. THE Frontend code and the Frontend build SHALL contain no secret values.
17. THE Dev_Stack SHALL keep the existing `.devcontainer/`, `docker-compose.yml` `db` service, `.env.example` and `scripts/` content and add the new code only under `/frontend` and `/backend`.

### Requirement 16: Logging and personal data

**User Story:** As a data protection reviewer, I want sensitive data kept out of logs, so that the POC does not leak personal data.

#### Acceptance Criteria

1. THE Backend SHALL NOT write a full IC_Number to any log.
2. THE Backend SHALL NOT write a password to any log.
3. WHEN the Backend logs a login failure or a Lockout, THE Backend SHALL log the event type and the User identifier and SHALL NOT log the submitted password.
4. THE seed data, test data and fixtures SHALL contain only fictional IC_Numbers and names.

### Requirement 17: Automated tests

**User Story:** As a developer, I want automated tests that run inside the containers, so that I can trust the behavior on any machine.

#### Acceptance Criteria

1. THE Backend SHALL include automated tests for login, lockout, case validation and case ownership.
2. THE Frontend SHALL include automated tests for the Login_Page form and the Case_Form.
3. WHEN a developer runs the documented test command, THE Dev_Stack SHALL run the Backend tests inside the `backend` container.
4. WHEN a developer runs the documented test command, THE Dev_Stack SHALL run the Frontend tests inside the `frontend` container.
5. THE Backend tests SHALL use a database that is separate from the development database.
6. WHEN the tests are added, THE project SHALL record the exact Backend and Frontend test commands in `.kiro/steering/tech.md`.
7. THE Backend tests SHALL cover the lockout boundary: the 5th Failed_Attempt sets Lockout, the 6th attempt returns status 423, and a login after the Lockout ends succeeds with the correct password.

### Requirement 18: Final acceptance scenarios

**User Story:** As a project owner, I want the end-to-end scenarios to work, so that I can accept this step of UC-01.

#### Acceptance Criteria

1. WHEN each seeded User logs in, THE e-Faraid SHALL land the User on the page of the User's Role, keep the User logged in after a refresh, and end the Session on "Log out".
2. WHEN a wrong password is entered for a seeded User, THE e-Faraid SHALL show the generic error "Invalid email or password".
3. WHEN a 6th login attempt is made after 5 Failed_Attempts, THE e-Faraid SHALL show that the account is locked.
4. WHEN an Applicant registers a Case with two Declared_Heirs and submits it, THE e-Faraid SHALL show a Reference_Number and still list the Case on `/my-cases` after a refresh.
5. WHILE a second Applicant is logged in, THE My_Cases_Page SHALL NOT list the first Applicant's Case.
6. WHEN an Officer opens `/work-queue`, THE Work_Queue_Page SHALL list the submitted Case.
7. IF an Applicant enters an invalid IC_Number or a future date of death, THEN THE Case_Form SHALL show an error next to that field.
