# Plasma group publications

A publications page that the group keeps up to date together. Everyone sees the page; people you invite can change the list.

## Set up (once)

1. On GitHub, create a new **public** repository, for example `publications`.
2. Click **uploading an existing file** and drag in everything from this folder. Commit.
3. Check that `.github/workflows/check-papers.yml` arrived. Computers often hide folders that start with a dot. If it is missing, choose **Add file > Create new file**, type `.github/workflows/check-papers.yml` as the name, and paste in the contents of that file.
4. **Settings > Pages**: under Branch choose `main` and `/ (root)`, then Save. After a few minutes the page is at `https://YOUR-NAME.github.io/publications/`.
5. **Settings > Actions > General > Workflow permissions**: tick **Allow GitHub Actions to create and approve pull requests**, then Save.
6. **Settings > Collaborators**: invite the group. Each person needs a free GitHub account.

## Add or correct a paper

Click **Add or correct a paper** on the page, paste the BibTeX at the end of `papers.bib`, and commit. The page updates in a few minutes.

Add `affil = {yes},` to an entry if the paper lists MSSL, or `affil = {no},` to keep it off the page.

## Find new papers

**Actions > Check for new papers > Run workflow.** If it finds any, it opens a pull request called "New papers to confirm". Read it, remove any that are wrong, and click **Merge** to put them on the page. Nothing runs on a schedule.

- Put the DOI of a paper that is not yours in `ignored.txt` so it is not suggested again.
- The run's summary also names papers with no recorded affiliation, for you to check.
- Most arXiv-only papers are not in Crossref. Add those by hand.

## Add a person

Add a line to `people.csv`: `First Last,0000-0000-0000-0000,2025-09-22,2029-09-30`. The dates are when they joined and when their membership ends, and can be left empty: `First Last,,,`. Members' names are bold on the page. The check stops looking for someone 18 months after their end date.

Everything here is public, including names, ORCID iDs and dates.
