-- 0033_jobsxml.sql -- career sites with one XML feed (ServiceNow), 2026-12-24.
-- ingest/adapters/jobsxml.py.

alter table companies drop constraint if exists companies_ats_check;
alter table companies add constraint companies_ats_check check (ats = any (array[
  'greenhouse', 'lever', 'ashby', 'workday', 'smartrecruiters', 'successfactors',
  'gem', 'oracle', 'atlassian', 'avature', 'socgen', 'jobsxml', 'aggregator']));
