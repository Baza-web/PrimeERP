# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""After a meeting: the follow-ups, the answers to objections and the manager's view."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, cstr, getdate, nowdate

from primeos.prime_os import watch
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user
from primeos.sales_pipeline import answers, follow_up, meeting, meeting_report

MANAGER = "test-meeting-manager@primeos.test"


class TestFollowUp(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company, self.other = companies[0], companies[1]
		_user(SALES_A, ["Sales Executive"], self.company)
		_user(SALES_B, ["Sales Executive"], self.other)
		_user(MANAGER, ["Sales Manager"], self.company)
		_user(NO_ROLE, [])
		self.tag = frappe.generate_hash(length=6)
		self.project = frappe.get_doc({"doctype": "Project", "project_name": f"Test After {self.tag}", "company": self.company}).insert().name
		self.today = getdate(nowdate())
		frappe.set_user(SALES_A)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def meet(self, lead=None, **sheet):
		made = meeting.start(self.project, lead=lead, name=f"Buyer {self.tag}")
		meeting.save(made["name"], json.dumps(sheet), finished=1)
		return made

	def open(self, lead):
		return {r.kind: r for r in frappe.get_all(follow_up.DOCTYPE, filters={"lead": lead, "status": "Open"}, fields=["name", "kind", "about", "due_on", "salesperson", "company"])}

	def test_a_finished_meeting_makes_them_once(self):
		made = self.meet(open_questions="How long is the lease?", next_step="Second visit", next_step_on=cstr(add_days(self.today, 5)))
		found = self.open(made["lead"])
		days = {kind: (getdate(r.due_on) - self.today).days for kind, r in found.items()}
		self.assertEqual(days, {"Thank-you": 0, "Written answers": 1, "Call": 3, "Next step": 5, "Weekly update": 7})
		self.assertEqual((found["Next step"].about, found["Written answers"].about), ("Second visit", "How long is the lease?"))
		self.assertEqual({(r.salesperson, r.company) for r in found.values()}, {(SALES_A, self.company)})
		meeting.save(made["name"], json.dumps({}), finished=1)
		self.assertEqual(len(self.open(made["lead"])), 5)
		self.assertEqual(len(meeting.of_lead(made["lead"])["follow_ups"]), 5)

	def test_nothing_twice_on_one_day_and_no_questions_no_answers(self):
		found = self.open(self.meet(next_step="Call back", next_step_on=cstr(add_days(self.today, 3)))["lead"])
		self.assertEqual(set(found), {"Thank-you", "Next step", "Weekly update"})
		found = self.open(self.meet(open_questions="Tax?", next_step="Send written answers", next_step_on=cstr(add_days(self.today, 1)))["lead"])
		self.assertNotIn("Next step", found)
		self.assertEqual((found["Written answers"].about, getdate(found["Written answers"].due_on)), ("Tax?", getdate(add_days(self.today, 1))))
		found = self.open(self.meet(open_questions="Tax?", next_step="Send written answers", next_step_on=cstr(add_days(self.today, 9)))["lead"])
		self.assertEqual(getdate(found["Written answers"].due_on), getdate(add_days(self.today, 1)))  # not later than promised
		self.assertIn("Next step", self.open(self.meet(next_step="Send written answers", next_step_on=cstr(self.today))["lead"]))

	def test_an_old_meeting_finished_late_leaves_the_newer_plan(self):
		old = meeting.start(self.project, name=f"Buyer {self.tag}")
		frappe.db.set_value("Client Meeting", old["name"], "held_on", add_days(self.today, -2))
		self.meet(lead=old["lead"], next_step="Reserve the home", next_step_on=cstr(add_days(self.today, 2)))
		before = self.open(old["lead"])
		meeting.save(old["name"], json.dumps({"open_questions": "Lease?"}), finished=1)
		after = self.open(old["lead"])
		self.assertEqual({k: after[k].name for k in before}, {k: r.name for k, r in before.items()})
		self.assertEqual(set(after) - set(before), {"Written answers"})

	def test_a_meeting_begun_by_mistake_is_put_away(self):
		made = meeting.start(self.project, name=f"Buyer {self.tag}")
		frappe.db.set_value("Client Meeting", made["name"], "held_on", add_days(self.today, -3))
		listed = lambda **how: [m.name for m in follow_up.to_do(**how)["unfinished"]]  # noqa: E731
		self.assertIn(made["name"], listed())
		frappe.set_user(SALES_B)
		self.assertNotIn(made["name"], listed(everyone=1))
		self.assertRaises(frappe.PermissionError, meeting.leave_off, made["name"])
		frappe.set_user(MANAGER)
		self.assertNotIn(made["name"], listed())
		self.assertIn(made["name"], listed(everyone=1))
		meeting.leave_off(made["name"])
		self.assertNotIn(made["name"], listed(everyone=1))
		self.assertFalse(self.open(made["lead"]))
		frappe.set_user(SALES_A)
		self.assertNotIn(made["name"], [m.name for m in meeting.unfinished(self.project)])
		self.assertRaises(frappe.ValidationError, meeting.leave_off, self.meet()["name"])

	def test_a_new_answer_never_takes_the_place_of_another(self):
		frappe.set_user(MANAGER)
		give = {"project": self.project, "heard": "Lease?", "say": "Here it is", "fact": "So many years.", "confirmed": 1}
		self.assertRaises(frappe.ValidationError, answers.save, topic="leasehold", is_new=1, **give)
		answers.save(topic="leasehold", **give)
		answers.save(topic="Pets", is_new=1, **give)
		self.assertRaises(frappe.ValidationError, answers.save, topic="PETS", is_new=1, **give)
		found = [a["topic"] for a in answers.list_for(self.project)["answers"]]
		self.assertEqual((found.count("Leasehold"), found.count("leasehold"), found.count("Pets")), (1, 0, 1))

	def test_one_not_to_be_contacted_gets_only_what_they_asked_for(self):
		lead = meeting.start(self.project, name=f"Buyer {self.tag}")["lead"]
		doc = frappe.get_doc("Lead", lead)
		doc.status = "Do Not Contact"
		doc.save()
		self.meet(lead=lead, open_questions="Tax?")
		self.assertEqual(set(self.open(lead)), {"Written answers"})

	def test_marking_a_lead_closes_what_is_open(self):
		made = self.meet()
		doc = frappe.get_doc("Lead", made["lead"])
		doc.status = "Do Not Contact"
		doc.save()
		self.assertFalse(self.open(made["lead"]))
		self.assertFalse(meeting.of_lead(made["lead"])["follow_ups"])

	def test_done_weekly_comes_again_until_left_out(self):
		made = self.meet()
		weekly = self.open(made["lead"])["Weekly update"]
		follow_up.done(weekly.name, "WhatsApp", note="Level 12 is poured")
		again = self.open(made["lead"])["Weekly update"]
		self.assertNotEqual(again.name, weekly.name)
		self.assertEqual(getdate(again.due_on), getdate(add_days(self.today, 7)))
		self.assertEqual(frappe.db.get_value(follow_up.DOCTYPE, weekly.name, ["status", "how", "done_by"]), ("Done", "WhatsApp", SALES_A))
		self.assertRaises(frappe.ValidationError, follow_up.done, weekly.name, "WhatsApp")
		follow_up.not_needed(again.name)
		self.assertNotIn("Weekly update", self.open(made["lead"]))

	def test_the_next_step_leads_to_the_next(self):
		made = self.meet(next_step="Call back", next_step_on=cstr(self.today))
		call = self.open(made["lead"])["Next step"]
		self.assertRaises(frappe.ValidationError, follow_up.done, call.name, "Pigeon")
		self.assertRaises(frappe.ValidationError, follow_up.done, call.name, "Call", None, "Second visit", cstr(add_days(self.today, -1)))
		follow_up.done(call.name, "Call", next_step="Second visit", next_on=cstr(add_days(self.today, 2)))
		new = self.open(made["lead"])["Next step"]
		self.assertEqual((new.about, frappe.db.get_value(follow_up.DOCTYPE, new.name, "meeting")), ("Second visit", made["name"]))
		follow_up.move(new.name, cstr(add_days(self.today, 4)))
		self.assertEqual(getdate(self.open(made["lead"])["Next step"].due_on), getdate(add_days(self.today, 4)))
		self.assertRaises(frappe.ValidationError, follow_up.move, new.name, "soon")

	def test_meeting_again_takes_the_place_of_the_earlier_plan(self):
		first = self.meet(open_questions="Tax?", next_step="Second visit", next_step_on=cstr(self.today))
		old = self.open(first["lead"])
		self.meet(lead=first["lead"])
		new = self.open(first["lead"])
		self.assertEqual(new["Written answers"].name, old["Written answers"].name)  # still owed
		self.assertNotIn("Next step", new)
		self.assertEqual(frappe.db.count(follow_up.DOCTYPE, {"lead": first["lead"], "status": "Open", "kind": "Weekly update"}), 1)

	def test_only_their_own_or_the_manager(self):
		made = self.meet()
		thanks = self.open(made["lead"])["Thank-you"].name
		for user in (SALES_B, NO_ROLE):
			frappe.set_user(user)
			self.assertRaises(frappe.PermissionError, follow_up.done, thanks, "Email")
		frappe.set_user("Administrator")
		_user("test-after-c@primeos.test", ["Sales Executive"], self.company)
		frappe.set_user("test-after-c@primeos.test")
		self.assertRaises(frappe.PermissionError, follow_up.done, thanks, "Email")
		self.assertNotIn(thanks, [r.name for r in follow_up.to_do(everyone=1)["rows"]])
		doc = frappe.get_doc(follow_up.DOCTYPE, thanks)
		doc.status = "Done"
		self.assertRaises(frappe.PermissionError, doc.save)
		frappe.set_user(MANAGER)
		self.assertNotIn(thanks, [r.name for r in follow_up.to_do()["rows"]])
		row = next(r for r in follow_up.to_do(everyone=1)["rows"] if r.name == thanks)
		self.assertEqual((row.mine, row.late, row.project_name), (False, 0, f"Test After {self.tag}"))
		follow_up.done(thanks, "Email")

	def test_the_panel_tells_the_salesperson(self):
		made = self.meet()
		self.assertIn(made["lead"], watch._met_leads([made["lead"]]))
		found = self.open(made["lead"])
		frappe.db.set_value(follow_up.DOCTYPE, found["Call"].name, "due_on", add_days(self.today, -1))
		rows = {r.name: r for r in watch._found(watch.BY_KEY["follow_ups"], [self.company], frappe.get_all, watch._settings())}
		self.assertEqual((rows[found["Call"].name].state, rows[found["Thank-you"].name].state), (watch.MISSED, watch.WAITING))
		self.assertNotIn(found["Weekly update"].name, rows)
		self.assertEqual(watch._people(watch.BY_KEY["follow_ups"], rows[found["Call"].name], {}), [SALES_A])

	def test_facts_are_shown_once_confirmed(self):
		def lease():
			return next(a for a in answers.list_for(self.project)["answers"] if a["topic"] == "Leasehold")
		self.assertTrue(lease()["needs"] and lease()["say"])
		give = {"project": self.project, "topic": "Leasehold", "heard": "Leasehold?", "say": "Here it is", "words": "lease\n\n freehold ", "fact": "It is so many years."}
		self.assertRaises(frappe.PermissionError, answers.save, **give)
		frappe.set_user(MANAGER)
		self.assertRaises(frappe.ValidationError, answers.save, **{**give, "fact": "", "confirmed": 1})
		answers.save(**give)
		self.assertEqual(lease()["draft"], "It is so many years.")
		frappe.set_user(SALES_A)
		self.assertEqual((lease()["fact"], lease()["needs"], "draft" in lease()), ("", True, False))
		self.assertIn("Leasehold", answers.unconfirmed(self.project))
		frappe.set_user(MANAGER)
		saved = answers.save(**give, confirmed=1)
		self.assertTrue(saved["confirmed_by"] and saved["confirmed_on"])
		frappe.set_user(SALES_A)
		self.assertEqual((lease()["fact"], lease()["needs"], lease()["words"]), ("It is so many years.", False, ["lease", "freehold"]))
		self.assertNotIn("Leasehold", answers.unconfirmed(self.project))
		frappe.set_user(MANAGER)
		answers.put_back(self.project, "Leasehold")
		self.assertFalse(lease()["own"])

	def test_an_added_answer_and_other_companies(self):
		frappe.set_user(MANAGER)
		answers.save(self.project, "Pets", "Can I keep a dog?", "I will ask for the house rules.", words="dog\npet", fact="Not settled")
		rows = answers.list_for(self.project)["answers"]
		self.assertEqual((rows[-1]["topic"], rows[-1]["added"], rows[-1]["needs"], len(rows)), ("Pets", True, True, len(answers.starters()) + 1))
		frappe.set_user(SALES_B)
		self.assertRaises(frappe.PermissionError, answers.list_for, self.project)
		frappe.set_user(NO_ROLE)
		self.assertRaises(frappe.PermissionError, answers.list_for, self.project)

	def test_what_the_manager_sees(self):
		hot = self.meet(timeline="Within a month", temperature="Hot", concerns=["Leasehold", "Price"], purpose="Rental income", bedrooms=2)
		self.meet(temperature="Hot", concerns=["Leasehold"], next_step="Second visit", next_step_on=cstr(self.today))
		left = meeting.start(self.project, name=f"Left {self.tag}")["name"]
		meeting.save(left, json.dumps({"stage": 4}))
		frappe.db.set_value("Client Meeting", left, "held_on", add_days(self.today, -2))
		self.assertRaises(frappe.PermissionError, meeting_report.overview, project=self.project)
		frappe.set_user(MANAGER)
		seen = meeting_report.overview(project=self.project)
		self.assertEqual((seen["meetings"], seen["finished"], seen["stopped"], seen["stages"]), (3, 2, 1, [{"what": 4, "n": 1}]))
		concerns = {c["what"]: c for c in seen["concerns"]}
		self.assertEqual((concerns["Leasehold"]["n"], concerns["Leasehold"]["unanswered"][0]["project"], concerns["Price"]["unanswered"]), (2, self.project, []))
		self.assertEqual([r["lead"] for r in seen["hot"]["rows"]], [hot["lead"]])
		self.assertEqual(seen["people"][0]["meetings"], 3)

	def test_they_go_with_the_lead_and_the_project(self):
		made = self.meet()
		frappe.set_user(MANAGER)
		answers.save(self.project, "Pets", "Can I keep a dog?", "I will ask.")
		frappe.set_user("Administrator")
		frappe.db.set_value("Lead", made["lead"], "prime_project", None)
		frappe.delete_doc("Project", self.project)
		self.assertFalse(frappe.db.count("Sales Answer", {"project": self.project}))
		self.assertTrue(self.open(made["lead"]))
		frappe.delete_doc("Lead", made["lead"])
		self.assertFalse(frappe.db.count(follow_up.DOCTYPE, {"lead": made["lead"]}))
