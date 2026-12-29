import requests
import time
import os
import sys

# GitHub personal access token - required for higher rate limits
# Create one at: https://github.com/settings/tokens (no special scopes needed)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
HEADERS = {
"Accept": "application/vnd.github+json",
"X-GitHub-Api-Version": "2022-11-28",
**({"Authorization": f"Bearer {GITHUB_TOKEN}"} if GITHUB_TOKEN else {}),
}

DEFAULT_QUERY = "language:python threading in:code"

def parse_args() -> tuple[str, str, bool]:
   args = [a for a in sys.argv[1:] if a != "--code"]
   code = "--code" in sys.argv

   if not args:
      print("Usage: puller.py [--code] [-q | --query <search>] <dest>")
      print("   -q | --query <search>     Designate a specific search query to the API request")
      print("                             (Defaults to \"language:python threading in:code\")")
      print("   --code                    Search file contents instead of repositories (needs GITHUB_TOKEN)")
      print("   <dest>                    Designate the file to place URL results into")
      sys.exit(1)

   query = DEFAULT_QUERY
   if args[0] in ("-q", "--query"):
      if len(args) < 3:
         print("Usage: puller.py [--code] [-q | --query <search>] <dest>")
         print("   -q | --query <search>     Designate a specific search query to the API request")
         print("   <dest>                    Designate the file to place URL results into")
         sys.exit(1)
      query = args[1]
      dest = args[2]
   else:
      dest = args[0]

   return query, dest, code


def search_repos(query: str, page: int, code: bool) -> list[dict]:
   """Fetch one page (100 repos, or 100 files with --code) from the GitHub search API."""
   url = "https://api.github.com/search/" + ("code" if code else "repositories")
   params = {
      "q": query,
      "per_page": 100,
      "page": page,
   }
   # Code search cannot sort by stars
   if not code:
      params |= {"sort": "stars", "order": "desc"}
   resp = requests.get(url, headers=HEADERS, params=params)

   # Surface rate-limit errors clearly
   if resp.status_code == 403:
      reset = resp.headers.get("X-RateLimit-Reset", "unknown")
      raise RuntimeError(
         f"Rate limited. Resets at unix timestamp {reset}. "
         "Set GITHUB_TOKEN to raise limits."
      )
   resp.raise_for_status()
   items = resp.json()["items"]
   return [item["repository"] for item in items] if code else items


def main():
   query, dest, code = parse_args()

   log_file = open(f"{dest}.log", "w")
   def log(message):
      print(message)
      print(message, file=log_file)

   all_urls: list[str] = []
   total_pages = 10

   log(f'Query : "{query}"')
   log(f"Output: {dest}\n")

   for page in range(1, total_pages + 1):
      log(f"Fetching page {page}/{total_pages}...")
      try:
         items = search_repos(query, page, code)
      except RuntimeError as e:
         log(f"Stopping early: {e}")
         break

      if not items:
         log("No more results.")
         break

      for repo in items:
         # Code search returns a repo once per matching file
         url = repo["html_url"] + ".git"
         if url not in all_urls:
            all_urls.append(url)
      log(f"  → {len(items)} results fetched (repos so far: {len(all_urls)})")

      # Respect GitHub's secondary rate limit: max 10 req/min for search
      if page < total_pages:
         time.sleep(6)

   with open(dest, "w") as f:
      f.write("\n".join(all_urls) + "\n")

   log(f"\nDone! {len(all_urls)} repo URLs written to '{dest}'")


if __name__ == "__main__":
   main()
   