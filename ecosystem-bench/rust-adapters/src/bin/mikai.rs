//! mikai233/hocon-rs adapter — parse a HOCON file, emit resolved tree as JSON.
//! hocon-rs is serde-native: parse directly into serde_json::Value.
use std::process::exit;
use mikai_hocon::Config;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 2 {
        eprintln!("usage: mikai <conf-file>");
        exit(2);
    }
    match Config::parse_file::<serde_json::Value>(&args[1], None) {
        Ok(v) => println!("{}", serde_json::to_string(&v).unwrap()),
        Err(e) => { eprintln!("ERROR: {e:?}"); exit(1); }
    }
}
