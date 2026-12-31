# Plasma group publications

The group's publications page: https://violet-dragon.github.io/Publication-tracker/

Anyone can read it and take a list of papers from it. People invited to this repository can change it.

## Get a list of papers (no account needed)

**From the website's own list.** On **Publications**, choose a name under **Person**, and a year if you like. **Copy this list** is for Word or email. **Download BibTeX** saves the papers showing as a `.bib` file.

![The Publications tab with one person chosen, showing their papers by year and the copy and download buttons](images/publications.png)

**Anyone's papers.** On **People**, click a group member's name, or enter any name and ORCID iD and press **Look up**. You can then:

- **Narrow the list** by first author or co-author, affiliation, topic, journal, or a search.
- **Tidy it** with **Edit list**: hide papers, or change their order within a year.
- **Add missing papers** by hand, or paste BibTeX from Google Scholar.
- **Copy list** or **Download BibTeX**.
- **Copy a graph** of the topics, journals or co-authors, as text or as an image.

![The People tab after looking up a made-up person, Jane Doe, with the filters, the copy buttons and a chart of topics](images/get-a-list.png)

*Jane Doe and these papers are made up for the picture.*

The **Tour** button shows each part on the page itself.

Nothing you do there is saved, or added to the website. Check the list before you use it:

- Papers that the publisher did not link to an ORCID iD or to MSSL can be missing.
- Conference abstracts are only included if you tick them.
- Topics come from OpenAlex, which assigns them automatically, so some can be wrong. **Edit topics** under the graph corrects them in your copy.
- Entries have the title, authors, journal, year and DOI, but usually no volume or page numbers.
- Google Scholar can shorten long author lists. These end in "et al.", so check that your name is still there.

## Ask to be added

Look yourself up on **People** and press the **Add** button. GitHub opens with a request filled in; press **Create**. You need a free GitHub account. If you were not invited to this repository, an editor has to add you, so nothing changes straight away. You can also just send an editor your name and ORCID iD.

## For editors

Everything here is public, including names, ORCID iDs and dates.

To invite an editor, go to **Settings > Collaborators**. Editors can change every file here, so a few are enough. Each needs a free GitHub account and has to accept the invitation.

### Add a person

1. On **People**, enter the name and ORCID iD and press **Look up**.
2. Under **Add to the website**, press the **Add** button. GitHub opens with everything filled in; press **Create** there once.

The person and all their papers that list MSSL are added after a few minutes, and the request closes by itself. Nobody has to confirm papers one by one. To leave a wrong one out, untick it first. If something could not be checked, the request stays open and says what to look at.

**Someone who was not invited sent a request?** It waits under **Issues** and changes nothing. Check the name and ORCID iD, add the person yourself as above, and close their request.

**Suggest people** lists MSSL authors who already publish with the members and work mostly on space plasma, the heliosphere or magnetospheres (at least half of their papers, by OpenAlex topic). Tick the ones in the group, or **Select all**, and press **Add**. Solar and planetary researchers can appear too, because the topics overlap.

### Add a member's new papers

**This happens by itself every Monday morning.** Members do not need an account and do not have to ask. What the update does depends on the person's affiliation in the public record:

| The record says | The weekly update |
|---|---|
| MSSL | adds the paper |
| Only "University College London" | adds it if the person has other papers that name MSSL, and asks an editor to check |
| Nothing, or UCL without MSSL | does not add it, and asks an editor to check |
| Another university | leaves it out |

If there is anything to check, an issue called "Papers to check" opens under **Issues**, with a link to each paper and what to do. Each paper is listed once, and `checked.txt` remembers which. Papers that were not added are only listed if they are from this year or last year; **Look up** shows the older ones.

To run the update now, open **Actions > Add people and their papers > Run workflow**. GitHub can switch the schedule off after 60 days without a change in this repository. The same page then has a button to switch it on again.

To add papers without waiting for Monday:

- **For one person:** on **People**, press the update symbol (a round arrow) beside their name. If it finds any, press the **Add** button, then **Create** on GitHub.
- **For all group members:** press **Update everyone's papers**, then **Create** on GitHub. It adds the same papers as the weekly update, but does not make the list to check.

Members who are not editors can do this too. Their request waits under **Issues** until an editor does the same check and closes it.

A very new paper may not be in the public records yet, so try again a week or two later. If it is listed under "Not added: no affiliation recorded", tick it before you press **Add**. If it is not found at all, add it by hand.

### Which papers are added

- A paper is added if the person's own affiliation on it is MSSL.
- Some publishers record only "University College London" although the paper prints MSSL. These count as MSSL if the person has other papers that name MSSL. They are in a list of their own, so they are easy to check.
- Not added automatically: papers with no affiliation recorded, papers from another UCL department, and conference abstracts. **Look up** lists them, and ticking one adds it.
- Not found at all: papers that carry neither the person's ORCID iD nor an MSSL affiliation in Crossref or OpenAlex. Add these by hand.

### Correct a paper, or add one by hand

Click **Add or correct a paper** on the page, paste the BibTeX at the end of `papers.bib`, and commit. The page updates in a few minutes. For someone who is not an editor, GitHub turns this into a pull request, which an editor can check and merge.

- Search the page for the title first. A paper that is pasted twice shows twice.
- Add `affil = {yes},` to an entry if the paper lists MSSL, or `affil = {no},` to keep it off the normal list. Readers can still see it by switching off **MSSL affiliation only**.
- To remove a wrong paper for good, delete it from `papers.bib` and put its DOI in `ignored.txt`. Unticking a paper writes the DOI and that person's ORCID iD there, so co-authors are not affected.

### Edit the list of people

Add or change a line in `people.csv`: `First Last,0000-0000-0000-0000,2025-09-22,2029-09-30,`. The dates are when they joined and when their membership ends, and can be left empty: `First Last,0000-0000-0000-0000,,,`. Members' names are bold on the page. Updates stop looking for someone 18 months after their end date.

**People** shows two lists, and the last column of `people.csv`, `group`, decides who is where:

- **Group members** (`yes` or empty): searched for every Monday.
- **Also published with MSSL** (`no`): searched for once a year, by the Monday update. Their MSSL papers stay on the website, and clicking the name shows them.

The update writes `no` by itself, once, when every paper newer than someone's last MSSL one names only other places. Years without papers, and papers with no affiliation recorded, are ignored. If that is wrong, press the symbol beside the name (a person with a plus), then **Create** on GitHub. That writes `yes`, which is never changed automatically. A late MSSL paper by someone in the second list is added sooner if a co-author in the group has it too, or by hand.

### Why the people on the list open at once

The Monday update, and every request to add papers, save what Crossref and OpenAlex answered in the folder `saved`. Clicking a name reads that and shows the date; **Check for newer** searches again. If a search fails, the older file stays. Do not edit these files by hand. Until the first run, and for people who are not on the list, the page searches live.

### Work on your own computer

Run `git pull` before you change anything, because people and papers added on the website are saved on GitHub first. To try the page, run `python -m http.server 8000` in this folder and open http://localhost:8000.

The rules for which papers count are in both `index.html` and `add_papers.py`. Change both together.

## Extra: the older check

**Actions > Check for new papers > Run workflow** searches Crossref only and opens a pull request for someone to confirm, instead of adding papers directly. **Update everyone's papers** does the same job with less work. To use the older check, first tick **Allow GitHub Actions to create and approve pull requests** in **Settings > Actions > General**.
