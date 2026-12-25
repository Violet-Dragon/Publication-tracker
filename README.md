# Plasma group publications

A publications page that the group keeps up to date together. Everyone sees the page; people you invite can change the list.

## Set up (once)

1. On GitHub, create a new **public** repository, for example `publications`.
2. Click **uploading an existing file** and drag in everything from this folder. Commit.
3. Check that `.github/workflows/check-papers.yml` arrived. Computers often hide folders that start with a dot. If it is missing, choose **Add file > Create new file**, type `.github/workflows/check-papers.yml` as the name, and paste in the contents of that file.
4. **Settings > Pages**: under Branch choose `main` and `/ (root)`, then Save. After a few minutes the page is at `https://YOUR-NAME.github.io/publications/`.
5. **Settings > Actions > General > Workflow permissions**: tick **Allow GitHub Actions to create and approve pull requests**, then Save.
6. **Settings > Collaborators**: invite the group. Each person needs a free GitHub account.

## Add a person

1. On the page, open **People** and enter the name and ORCID iD, then press **Look up**.
2. Press **Add**. GitHub opens with everything filled in; press **Create** there once.

The person and all their papers that list MSSL are added after a few minutes. Nobody has to confirm papers one by one. To leave a wrong one out, untick it in the optional list first.

**Suggest people** on the same tab lists MSSL authors who already publish with the members and work mostly on space plasma, the heliosphere or magnetospheres (at least half of their papers, by OpenAlex topic). Tick the ones in the group, or **Select all**, and press **Add**. Solar and planetary researchers can appear too, because the topics overlap.

**Update everyone's papers** on the same tab finds new papers for the whole group.

- Only people invited to the repository can do this. Issues must be switched on in the repository settings.
- If something could not be checked, the GitHub issue stays open and says what to look at.
- Some publishers record only "University College London" although the paper prints MSSL. These count as MSSL if the person has other papers that name MSSL. They are in a list of their own, so they are easy to check.
- Not added automatically: papers with no affiliation recorded, papers from another UCL department, and conference abstracts. **Look up** lists them, and ticking one adds it.
- Not found at all: papers that carry neither the person's ORCID iD nor an MSSL affiliation in Crossref or OpenAlex. Add these by hand.
- To remove a wrong paper for good, delete it from `papers.bib` and put its DOI in `ignored.txt`. Unticking a paper writes the DOI and that person's ORCID iD there, so co-authors are not affected.

## Correct a paper, or add one by hand

Click **Add or correct a paper** on the page, paste the BibTeX at the end of `papers.bib`, and commit. The page updates in a few minutes.

Add `affil = {yes},` to an entry if the paper lists MSSL, or `affil = {no},` to keep it off the page.

## Find new papers

**Actions > Check for new papers > Run workflow.** If it finds any, it opens a pull request called "New papers to confirm". Read it, remove any that are wrong, and click **Merge** to put them on the page. Nothing runs on a schedule.

- Put the DOI of a paper that is not yours in `ignored.txt` so it is not suggested again.
- The run's summary also names papers with no recorded affiliation, for you to check.
- Most arXiv-only papers are not in Crossref. Add those by hand.

## Edit the list of people

Add or change a line to `people.csv`: `First Last,0000-0000-0000-0000,2025-09-22,2029-09-30`. The dates are when they joined and when their membership ends, and can be left empty: `First Last,,,`. Members' names are bold on the page. The check stops looking for someone 18 months after their end date.

Everything here is public, including names, ORCID iDs and dates.
