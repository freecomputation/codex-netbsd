// SPDX-License-Identifier: Apache-2.0
//! Exercise the exact Tokio library selected by the Codex build.

use std::io;
use std::process::{Command, Stdio};
use std::time::Duration;

use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::process::{ChildStderr, ChildStdout};

async fn after_exit() -> io::Result<()> {
    // Do not pass toolchain settings such as MALLOC_CONF to the fixture.
    let mut child = Command::new("/bin/sh")
        .env_clear()
        .args(["-c", "printf out; printf err >&2"])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;

    // Make the race deterministic. Both writers are gone before the event
    // loop registers the read ends. Buffered data and EOF must still arrive.
    assert!(child.wait()?.success());
    let mut stdout = ChildStdout::from_std(child.stdout.take().unwrap())
        .expect("register stdout after child exit");
    let mut stderr = ChildStderr::from_std(child.stderr.take().unwrap())
        .expect("register stderr after child exit");
    let mut out = Vec::new();
    let mut err = Vec::new();
    stdout.read_to_end(&mut out).await?;
    stderr.read_to_end(&mut err).await?;
    assert_eq!(out, b"out");
    assert_eq!(err, b"err");
    Ok(())
}

async fn while_running() -> io::Result<()> {
    let mut child = tokio::process::Command::new("/bin/cat")
        .env_clear()
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .kill_on_drop(true)
        .spawn()?;
    let mut stdin = child.stdin.take().unwrap();
    stdin.write_all(b"NetBSD child pipes\n").await?;
    drop(stdin);
    let output = child.wait_with_output().await?;
    assert!(output.status.success());
    assert_eq!(output.stdout, b"NetBSD child pipes\n");
    assert!(output.stderr.is_empty());
    Ok(())
}

fn main() -> io::Result<()> {
    let runtime = tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()?;
    runtime.block_on(async {
        tokio::time::timeout(Duration::from_secs(20), async {
            after_exit().await?;
            while_running().await
        })
        .await
        .expect("child pipe test timed out")
    })?;
    println!("PASS  stdout and stderr after exit, live stdin and EOF");
    Ok(())
}
