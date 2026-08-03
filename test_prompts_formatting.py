import prompts

def run_prompt_formatting_tests():
    print("Testing prompt template string formatting...")

    # 1. CODEBASE_UNDERSTANDING_PROMPT
    res1 = prompts.CODEBASE_UNDERSTANDING_PROMPT.format(
        request="test request",
        tree="test tree",
        metadata="test metadata",
        snippets="test snippets"
    )
    assert "test request" in res1, "CODEBASE_UNDERSTANDING_PROMPT failed"
    print("✓ CODEBASE_UNDERSTANDING_PROMPT format test passed.")

    # 2. PLANNING_PROMPT
    res2 = prompts.PLANNING_PROMPT.format(
        request="test request",
        summary="test summary",
        candidate_files_content="test content"
    )
    assert "test request" in res2 and '"interpretation"' in res2, "PLANNING_PROMPT failed"
    print("✓ PLANNING_PROMPT format test passed.")

    # 3. CODE_MODIFICATION_PROMPT
    res3 = prompts.CODE_MODIFICATION_PROMPT.format(
        request="test request",
        plan="test plan",
        file_path="app/models/note.model.js",
        current_content="test current"
    )
    assert "app/models/note.model.js" in res3, "CODE_MODIFICATION_PROMPT failed"
    print("✓ CODE_MODIFICATION_PROMPT format test passed.")

    # 4. REPAIR_PROMPT
    res4 = prompts.REPAIR_PROMPT.format(
        file_path="app/models/note.model.js",
        error_output="test error",
        current_content="test current"
    )
    assert "test error" in res4, "REPAIR_PROMPT failed"
    print("✓ REPAIR_PROMPT format test passed.")

    # 5. DIFF_REVIEW_PROMPT
    res5 = prompts.DIFF_REVIEW_PROMPT.format(
        request="test request",
        git_diff="test diff"
    )
    assert '"satisfies_request"' in res5 and "test diff" in res5, "DIFF_REVIEW_PROMPT failed"
    print("✓ DIFF_REVIEW_PROMPT format test passed.")

    # 6. DIFF_REPAIR_PROMPT
    res6 = prompts.DIFF_REPAIR_PROMPT.format(
        request="test request",
        file_path="app/models/note.model.js",
        issues_found="test issues",
        suggested_fixes="test fixes",
        current_content="test content"
    )
    assert "test issues" in res6, "DIFF_REPAIR_PROMPT failed"
    print("✓ DIFF_REPAIR_PROMPT format test passed.")

    # 7. SUMMARY_PROMPT
    res7 = prompts.SUMMARY_PROMPT.format(
        request="test request",
        plan="test plan",
        git_diff="test diff",
        validation_results="test validation",
        status="SUCCESS"
    )
    assert "SUCCESS" in res7, "SUMMARY_PROMPT failed"
    print("✓ SUMMARY_PROMPT format test passed.")

    print("\nALL 7 PROMPT TEMPLATE FORMATTING TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    run_prompt_formatting_tests()
