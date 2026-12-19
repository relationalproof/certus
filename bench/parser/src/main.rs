use html5ever::{parse_document, tendril::TendrilSink};
use markup5ever_rcdom::{NodeData, RcDom};
use std::{
    hint::black_box,
    io::{self, Read},
    time::Instant,
};

mod html {
    include!(concat!(env!("OUT_DIR"), "/html.rs"));
}

fn reference(input: &[u8]) -> RcDom {
    let mut options = html5ever::ParseOpts::default();
    options.tree_builder.scripting_enabled = false;
    parse_document(RcDom::default(), options)
        .from_utf8()
        .read_from(&mut &input[..])
        .unwrap()
}

fn bench<T>(input: &[u8], count: usize, parse: impl Fn(&[u8]) -> T) {
    black_box(parse(input));
    let start = Instant::now();
    for _ in 0..count {
        black_box(parse(black_box(input)));
    }
    println!("{}", start.elapsed().as_nanos());
}

fn main() {
    let mut bytes = Vec::new();
    io::stdin().read_to_end(&mut bytes).unwrap();
    let mut args = std::env::args().skip(1);
    match args.next().unwrap().as_str() {
        "rust" => bench(&bytes, args.next().unwrap().parse().unwrap(), html::parse),
        "html5ever" => bench(&bytes, args.next().unwrap().parse().unwrap(), reference),
        "dump" => {
            for (p, text, a, b, implied) in html::parse(&bytes) {
                println!(
                    "{} {} {} {}",
                    p,
                    if text {
                        "T"
                    } else if implied == html::IMPLIED_HEAD {
                        "H"
                    } else if implied == html::IMPLIED_BODY {
                        "D"
                    } else if implied == html::IMPLIED_TBODY {
                        "B"
                    } else {
                        "E"
                    },
                    a,
                    b
                );
            }
        }
        "reference" => {
            let dom = reference(&bytes);
            let mut stack = vec![(0, dom.document.clone())];
            let mut id = 0;
            while let Some((mut parent, node)) = stack.pop() {
                if let NodeData::Element { ref name, .. } = node.data {
                    id += 1;
                    println!("{} {}", parent, name.local);
                    parent = id;
                }
                for child in node.children.borrow().iter().rev() {
                    stack.push((parent, child.clone()));
                }
            }
        }
        _ => panic!("use rust COUNT, html5ever COUNT, dump or reference"),
    }
}
