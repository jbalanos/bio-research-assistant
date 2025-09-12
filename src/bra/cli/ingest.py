"""Ingestion pipeline CLI commands with real PubMed functionality."""

from __future__ import annotations
import json, pathlib, yaml, hashlib
from datetime import datetime, timezone
import click
from bra.pipelines.ingestion.connectors.pubmed import PubMedConnector 
from bra.pipelines.ingestion.connectors.base import SyncRequest

def _canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

def _sha256(s: str) -> str:
    return "sha256:" + hashlib.sha256(s.encode("utf-8")).hexdigest()

def run_pubmed(cfg: dict, cursor_in: dict | None, run_id: str) -> dict:
    c = PubMedConnector(api_key=None)  # add API key if you have one
    req: SyncRequest = {
        "since": cfg.get("since"),
        "until": cfg.get("until"),
        "query": cfg.get("query"),
        "oa_only": False,
        "article_types": cfg.get("article_types", []),
        "cursor": cursor_in,
        "run_id": run_id,
    }
    return c.sync(req)

@click.group()
def ingest():
    """Ingestion pipeline commands for testing individual components."""
    pass

@ingest.command()
@click.option("-c", "--config", default="ingest_config.yaml", 
              help="YAML configuration file (default: ingest_config.yaml)")
@click.option("--cursor", default=None, 
              help="path to previous cursor.json for pagination")
@click.option("--out", default="out", 
              help="output directory (default: out)")
def pubmed(config, cursor, out):
    """Connect to PubMed and retrieve documents using YAML config.
    
    Example:
        bra ingest pubmed -c my_config.yaml --out results/
        bra ingest pubmed --cursor results/cursor.json --out results/
    """
    try:
        cfg = yaml.safe_load(open(config, "r"))
    except FileNotFoundError:
        click.echo(f"Error: Configuration file '{config}' not found", err=True)
        click.echo("Create a YAML config file with PubMed settings", err=True)
        raise click.Abort()
    
    outdir = pathlib.Path(out)
    outdir.mkdir(parents=True, exist_ok=True)

    run_id = f"ingest-{datetime.now(timezone.utc).isoformat()}"
    cursor_in = json.load(open(cursor)) if cursor else None

    # Get PubMed configuration
    try:
        pubmed_cfg = cfg["sources"]["pubmed"]
    except KeyError:
        click.echo("Error: No 'sources.pubmed' section found in config", err=True)
        raise click.Abort()
    
    click.echo(f"🔗 Starting PubMed ingestion")
    click.echo(f"   Config: {config}")
    click.echo(f"   Output: {outdir}")
    if cursor_in:
        click.echo(f"   Cursor: continuing from {cursor}")
    click.echo()

    resp = run_pubmed(pubmed_cfg, cursor_in, run_id)

    # Write batch (normalized items) as newline-delimited JSON
    items_path = outdir / "pubmed_items.ndjson"
    with open(items_path, "a", encoding="utf-8") as f:
        for it in resp["items"]:
            f.write(_canonical_json(it) + "\n")

    # Create manifest
    manifest = {
        "run_id": run_id,
        "source": "pubmed",
        "started_at": run_id.replace("ingest-", ""),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "policy": {
            "since": pubmed_cfg.get("since"),
            "until": pubmed_cfg.get("until"),
            "article_types": pubmed_cfg.get("article_types", []),
            "query": pubmed_cfg.get("query"),
        },
        "input_cursor": cursor_in,
        "output_cursor": resp.get("next_cursor"),
        "tool_versions": {"connector_pubmed": "1.0.0-metapub-abstracts"},
        "stats": resp.get("stats", {}),
        "warnings": resp.get("warnings", []),
    }
    manifest_json = _canonical_json(manifest)
    manifest["manifest_sha256"] = _sha256(manifest_json)

    manifest_path = outdir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(_canonical_json(manifest) + "\n")

    # Write next cursor separately for the next run
    next_cursor = resp.get("next_cursor")
    if next_cursor:
        with open(outdir / "cursor.json", "w", encoding="utf-8") as f:
            f.write(_canonical_json(next_cursor))

    click.echo(f"✅ Items written: {items_path}")
    click.echo(f"📋 Manifest: {manifest_path}")
    if next_cursor:
        click.echo(f"🔄 Next cursor: {outdir/'cursor.json'}")
    else:
        click.echo("🏁 No next cursor (page exhausted).")
    
    # Show stats
    stats = resp.get("stats", {})
    click.echo(f"\nStats: {stats.get('fetched', 0)} items fetched, {stats.get('pages', 0)} API pages")