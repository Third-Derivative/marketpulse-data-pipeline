import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

DATE_PATTERN = re.compile(
    r"([A-Z][a-z]{2})[a-z]*[ _]+(\d{1,2})(?:st|nd|rd|th)?,?[ _]+(\d{4})")


def find_date(text: str) -> Optional[datetime]:
    """Find a date such as 'Sep 7 2025', 'September_7_2025' or
    'September 7th, 2025'. Returns None if there is none."""
    for month, day, year in DATE_PATTERN.findall(text):
        try:
            return datetime.strptime(f"{month} {day} {year}", "%b %d %Y")
        except ValueError:
            continue
    return None


def long_date(date: datetime) -> str:
    """Write a date as 'September 7th, 2025'."""
    suffix = "th"
    if date.day not in (11, 12, 13):
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(date.day % 10, "th")
    return f"{date:%B} {date.day}{suffix}, {date.year}"


def require_api_key() -> str:
    """Return the OpenAI key from the environment, or stop with a message."""
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise SystemExit(
            "The summary step needs an OpenAI key. "
            "Set the OPENAI_API_KEY environment variable first.")
    return key


class NewsletterProcessor:
    """Process newsletter documents through OpenAI API"""

    def __init__(self, model: str = "gpt-3.5-turbo-1106"):
        """
        Initialize with OpenAI client and configuration

        Args:
            model: OpenAI model to use
        """
        api_key = require_api_key()
        try:
            import openai
        except ImportError:
            raise SystemExit(
                "The summary step needs the package 'openai'. "
                "Run: pip install -r requirements.txt") from None

        self.rate_limit_error = openai.RateLimitError
        self.client = openai.OpenAI(api_key=api_key)
        self.model = model


    def _create_prompt(self, text: str, date_info: str = None) -> str:
        """Create the extraction prompt for the newsletter"""
        date_instruction = f"Use this date: {date_info}. " if date_info else "Find the date in the newsletter text. "

        return f"""Extract ALL key information from this newsletter into a single dense paragraph.

        IMPORTANT: {date_instruction}Start with "On [DATE], Morning Brew reported..." using the actual date.

        Include:
        - The date (from filename or newsletter text)
        - Market movements with exact numbers and percentages
        - All major stories with specific numbers, dollar amounts, and percentages
        - Company actions, regulatory decisions, and political developments
        - Key implications and context

        Newsletter text: {text}

        Write summary starting with the real date:"""

    def process_document(self, text: str, doc_id: str = None, filename: str = None) -> Optional[str]:
        """
        Process a single document through OpenAI API

        Args:
            text: The document text to process
            doc_id: Optional identifier for logging
            filename: Optional filename to extract date from

        Returns:
            Processed summary or None if failed
        """
        # Extract date from filename if available
        date_info = None
        if filename:
            found = find_date(filename)
            if found:
                date_info = long_date(found)
                logger.info(f"Extracted date from filename: {date_info}")
            else:
                logger.warning(f"No date found in filename: {filename}")

        # Process through API with retries
        max_retries = 3
        for attempt in range(max_retries):
            try:
                logger.info(f"Processing document {doc_id} (attempt {attempt + 1})")

                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system",
                            "content": "You are a data extraction specialist. Create dense, comprehensive summaries that preserve all important facts, numbers, and context from newsletters."
                        },
                        {
                            "role": "user",
                            "content": self._create_prompt(text, date_info)
                        }
                    ],
                    temperature=0.3,  # Lower temperature for consistency
                    max_tokens=1200   # Generous output allowance for dense paragraphs
                )

                result = response.choices[0].message.content

                if result and date_info:
                    result = result.replace("[date]", date_info)
                    result = result.replace("[DATE]", date_info)

                return result

            except self.rate_limit_error as e:
                wait_time = min(60 * (2 ** attempt), 300)  # Exponential backoff, max 5 min
                logger.warning(f"Rate limit hit: {e}. Waiting {wait_time}s...")
                time.sleep(wait_time)

            except Exception as e:
                logger.error(f"Error processing document {doc_id}: {e}")
                if attempt == max_retries - 1:
                    logger.error(f"Failed to process document {doc_id} after {max_retries} attempts")
                    return None
                time.sleep(5)

        return None

    def process_batch(self, documents: List[Dict],
                      earlier: Optional[List[Dict]] = None) -> List[Dict]:
        """
        Process multiple documents with progress tracking

        Args:
            documents: The newsletters
            earlier: Results of an earlier try. They are kept, and their
                newsletters are not sent again.
        """
        results = list(earlier or [])
        done = {result['id'] for result in results}
        documents = [doc for doc in documents if doc.get('id') not in done]
        total = len(documents)

        # Use the output directory that was set by the pipeline
        output_dir = getattr(self, 'output_dir', None)
        if output_dir is None:
            # Fallback for standalone usage
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_dir = Path(f"processed_{timestamp}")
            output_dir.mkdir(exist_ok=True)
        else:
            output_dir = Path(output_dir)
            output_dir.mkdir(exist_ok=True)

        # Create subdirectory for individual files
        individual_dir = output_dir / "individual_summaries"
        individual_dir.mkdir(exist_ok=True)

        logger.info(f"Starting processing of {total} documents")
        logger.info(f"Output directory: {output_dir}")

        for i, doc in enumerate(documents, 1):
            doc_id = doc.get('id', f'doc_{i}')
            logger.info(f"Processing {i}/{total}: {doc_id}")

            # Process the document
            summary = self.process_document(doc['text'], doc_id, doc.get('filename'))

            if summary:
                # Extract date from summary for sorting (it opens with "On [date],")
                found = find_date(summary[:60])
                doc_date = found.strftime("%Y-%m-%d") if found else None

                result = {
                    'id': doc_id,
                    'filename': doc.get('filename', 'unknown'),
                    'summary': summary,
                    'date_string': doc_date,
                    'processed_at': datetime.now().isoformat(),
                    'word_count': len(summary.split())
                }
                results.append(result)

                # Save individual file
                individual_file = individual_dir / f"{doc_id}.txt"
                with open(individual_file, 'w', encoding='utf-8') as f:
                    f.write(summary)

                # Also save to JSONL for metadata
                jsonl_file = output_dir / "processed_metadata.jsonl"
                with open(jsonl_file, 'a') as f:
                    f.write(json.dumps(result) + '\n')

                logger.info(f"Successfully processed {doc_id} ({len(summary.split())} words)")
            else:
                logger.error(f"Failed to process {doc_id}")

            if i < total:
                time.sleep(1)

        # Sort results by date (reverse chronological)
        results = sorted(results, key=lambda x: x.get('date_string') or '', reverse=True)

        # Create combined file in reverse chronological order
        combined_file = output_dir / "training_data_combined.txt"
        with open(combined_file, 'w', encoding='utf-8') as f:
            for result in results:
                f.write(result['summary'])
                f.write("\n\n")

        # Create CSV-ready file
        csv_file = output_dir / "summaries_for_csv.txt"
        with open(csv_file, 'w', encoding='utf-8') as f:
            f.write("document_id|summary\n")  # Header
            for result in results:
                # Escape any pipes in the summary
                clean_summary = result['summary'].replace('|', '\\|')
                f.write(f"{result['id']}|{clean_summary}\n")

        logger.info(f"Completed processing. {len(results) - len(done)}/{total} successful")
        logger.info(f"Individual files saved in: {individual_dir}")
        logger.info(f"Combined file (reverse chronological): {combined_file}")
        logger.info(f"CSV-ready file: {csv_file}")

        return results


def load_documents(directory: str) -> List[Dict]:
    """
    Load all text documents from a directory

    Args:
        directory: Path to directory containing text files

    Returns:
        List of document dictionaries
    """
    documents = []
    path = Path(directory)

    if not path.exists():
        logger.error(f"Directory {directory} does not exist")
        return documents

    # Support both .txt files and other text formats
    for file_path in path.glob("*.txt"):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                if content.strip():  # Only add non-empty files
                    documents.append({
                        'id': file_path.stem,
                        'filename': file_path.name,
                        'text': content
                    })
                    logger.info(f"Loaded {file_path.name}")
        except Exception as e:
            logger.error(f"Error loading {file_path}: {e}")

    logger.info(f"Loaded {len(documents)} documents")
    return documents

def main():
    """Main execution function"""
    # Configuration
    TEXT_DIR = "extracted_text"  # Change this to your directory

    print("\nMorning Brew OCR Text Processing Tool")
    print("-" * 30)

    # Load documents
    documents = load_documents(TEXT_DIR)

    if not documents:
        print("No documents found to process")
        return

    # Confirm before processing
    response = input(f"\nProceed with processing {len(documents)} documents? (y/n): ")
    if response.lower() != 'y':
        print("Processing cancelled")
        return

    # Process documents
    processor = NewsletterProcessor()
    results = processor.process_batch(documents)

    print("\nProcessing complete!")
    print("Check your output files for the processed summaries.")


if __name__ == "__main__":
    main()
