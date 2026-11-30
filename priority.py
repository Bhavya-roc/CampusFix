
class Complaint:

    def __init__(self, complaint_id, severity, waiting_days, affected_people):

        self.complaint_id = complaint_id
        self.severity = int(severity)
        self.waiting_days = int(waiting_days)
        self.affected_people = int(affected_people)

        self.priority_score = 0

    def calculate_priority(self):

        days = min(self.waiting_days, 10)
        people = min(self.affected_people, 10)

        self.priority_score = (
            self.severity * 10
            + days * 2
            + people * 5
        )

        return self.priority_score


def rank_complaints(rows):

    ranked = []

    for row in rows:

        complaint = Complaint(
            row["complaint_id"],
            row["severity"],
            row["waiting_days"],
            row["affected_people"]
        )

        score = complaint.calculate_priority()

        # Store the score directly inside the complaint dictionary
        row["priority_score"] = score

        ranked.append(row)

    # Sort complaints by priority, highest first
    ranked.sort(
        key=lambda item: item["priority_score"],
        reverse=True
    )

    return ranked
