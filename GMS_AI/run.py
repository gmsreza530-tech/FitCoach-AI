import argparse

from gms_ai.graph import run_business_task


def main() -> None:
    parser = argparse.ArgumentParser(description="GMS AI — FitCoach business task runner")
    parser.add_argument("task", help="Task for GMS AI to analyze and delegate")
    args = parser.parse_args()

    result = run_business_task(args.task)
    print("\n=== GMS AI REPORT ===\n")
    print(result["report"])
    print("\n=== APPROVAL CHECK ===\n")
    if result["approval_required"]:
        print("Human approval required before these actions:")
        for action in result["approval_reasons"]:
            print(f"- {action}")
    else:
        print("No consequential external action was requested by this plan.")
    print("\nNote: V1 prepares recommendations only; it does not execute external actions.")


if __name__ == "__main__":
    main()
