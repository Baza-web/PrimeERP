# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The sample data itself. Every person, business, project and deed here is invented; phone numbers
are of the form 077 000 0xxx, which nobody holds, and emails are on example.com.

Dates are days from the day it is loaded (-30: a month ago), so it always looks current. `company`
is a place in the site's list of companies, not a name: the sample is spread over whichever
companies the site has."""

LANDOWNERS = [
	# name, type, company, NIC or registration number, address
	("Wimalasiri Rajakaruna", "Individual", 0, "195000000V", "Old Kesbewa Road, Nugegoda"),
	("Leelawathie Rajakaruna", "Individual", 0, "195300000V", "Old Kesbewa Road, Nugegoda"),
	("Gamini Tennekoon", "Individual", 1, "195800000V", "Katugastota Road, Kandy"),
	("Nagodagamuwa Estates (Sample) Ltd", "Company", 2, "PV 00000", "Beliatta Road, Tangalle"),
	("Shirani Ilangakoon", "Individual", 3, "196100000V", "Lewis Place, Negombo"),
	("Sivapalan Thambirajah", "Individual", 4, "195500000V", "Hospital Road, Jaffna"),
]

PARCELS = [
	# name, company, status, location, perches, asking, owners, due diligence, bought (price, deed, day)
	("Nelum Court, Rajagiriya", 0, "Acquired", "Buthgamuwa Road, Rajagiriya", 86, 430_000_000,
		[("Wimalasiri Rajakaruna", 60), ("Leelawathie Rajakaruna", 40)],
		[("Title search, 30 years", "Cleared"), ("Survey plan", "Cleared"), ("Street line certificate", "Cleared")],
		(415_000_000, "Deed 0001/SAMPLE", -330)),
	("Sandalwood Rise, Kandy", 1, "Acquired", "Aniwatta, Kandy", 120, 264_000_000,
		[("Gamini Tennekoon", 100)],
		[("Title search, 30 years", "Cleared"), ("Landslide clearance (NBRO)", "Cleared")],
		(255_000_000, "Deed 0002/SAMPLE", -270)),
	("Thambili Bay Villas, Tangalle", 2, "Acquired", "Goyambokka, Tangalle", 310, 341_000_000,
		[("Nagodagamuwa Estates (Sample) Ltd", 100)],
		[("Coast conservation permit", "Cleared"), ("Title search, 30 years", "Cleared")],
		(330_000_000, "Deed 0003/SAMPLE", -345)),
	("Lagoon-side land, Negombo", 3, "Due Diligence", "Lewis Place, Negombo", 95, 199_500_000,
		[("Shirani Ilangakoon", 100)],
		[("Title search, 30 years", "In Progress"), ("Survey plan", "Pending"), ("Coast conservation permit", "Issue Found")],
		None),
	("Palmyrah Gardens land, Jaffna", 4, "Negotiation", "Hospital Road, Jaffna", 140, 168_000_000,
		[("Sivapalan Thambirajah", 100)], [("Title search, 30 years", "Cleared")], None),
	("Hill-top land, Bandarawela", 1, "Prospecting", "Haputale Road, Bandarawela", 200, 90_000_000,
		[("Gamini Tennekoon", 100)], [], None),
	("Roadside land, Homagama", 0, "Rejected", "High Level Road, Homagama", 60, 72_000_000,
		[("Leelawathie Rajakaruna", 100)], [("Title search, 30 years", "Issue Found")], None),
]

PROJECTS = {
	"nelum": {
		"parcel": "Nelum Court, Rajagiriya", "prefix": "NC", "tower": "Nelum Tower", "floors": 6, "starts": -300, "ends": 210,
		"views": ["Parliament lake view", "City view", "Garden view", "City view"],
		"types": [
			# name, kind, bedrooms, sq ft, class, LKR a sq ft, places on the floor
			("Two bedroom", "Apartment", 2, 1_050, "Standard", 38_000, (1, 2)),
			("Three bedroom", "Apartment", 3, 1_460, "Standard", 39_500, (3, 4)),
			("Penthouse", "Apartment", 4, 2_900, "Penthouse", 52_000, ()),
		],
		"budget": ("Approved", [
			("Land", "Land and stamp duty", 431_600_000), ("Construction", "Structure and finishes", 790_000_000),
			("Professional Fees", "Architect, engineer and QS", 46_000_000), ("Marketing", "Launch and show apartment", 22_000_000),
			("Contingency", "5% of construction", 39_500_000),
		]),
		"stages": [
			# name, share, status, percent, target day, done day
			("Piling and foundation", 15, "Completed", 100, -200, -195),
			("Structure", 30, "Completed", 100, -40, -28),
			("Brickwork and plaster", 20, "In Progress", 55, 35, None),
			("Services: water, power and lifts", 15, "Delayed", 20, -12, None),
			("Finishes", 15, "Pending", 0, 150, None),
			("Handover", 5, "Pending", 0, 205, None),
		],
		"reports": [
			(-28, 45, "Roof slab poured. Water tanks lifted on to the roof."),
			(-7, 56, "Brickwork finished to floor 4. The lift contractor is two weeks behind; a second crew starts on Monday."),
		],
	},
	"sandalwood": {
		"parcel": "Sandalwood Rise, Kandy", "prefix": "SR", "tower": "Main building", "floors": 5, "starts": -150, "ends": 420,
		"views": ["Hanthana mountain view", "Hanthana mountain view", "Town view", "Garden view"],
		"types": [
			("One bedroom", "Apartment", 1, 720, "Standard", 31_000, (1,)),
			("Two bedroom", "Apartment", 2, 1_120, "Standard", 30_500, (2, 3, 4)),
		],
		"budget": ("Submitted for Approval", [
			("Land", "Land and stamp duty", 265_200_000), ("Construction", "Structure and finishes", 410_000_000),
			("Professional Fees", "Architect, engineer and QS", 24_500_000), ("Marketing", "Launch", 9_000_000),
		]),
		"stages": [
			("Site clearing and retaining wall", 15, "Completed", 100, -70, -62),
			("Foundation", 20, "In Progress", 70, 20, None),
			("Structure", 35, "Pending", 0, 190, None),
			("Finishes", 30, "Pending", 0, 400, None),
		],
		"reports": [(-10, 26, "Retaining wall finished and drained. Foundation beams on the north side are being tied.")],
	},
	"thambili": {
		"parcel": "Thambili Bay Villas, Tangalle", "prefix": "TB", "tower": "", "floors": 1, "starts": -330, "ends": -20,
		"views": ["Sea view", "Sea view", "Sea view", "Garden view", "Garden view", "Garden view", "Sea view", "Sea view"],
		"types": [
			("Beach villa", "House", 4, 3_100, "", 34_000, (1, 2, 3, 7, 8)),
			("Garden villa", "House", 3, 2_350, "", 30_000, (4, 5, 6)),
		],
		"budget": ("Approved", [
			("Land", "Land and stamp duty", 343_200_000), ("Construction", "Eight villas and the pool", 298_000_000),
			("Marketing", "Show villa", 8_500_000),
		]),
		"stages": [
			("Foundations", 20, "Completed", 100, -250, -255),
			("Walls and roofs", 40, "Completed", 100, -130, -118),
			("Finishes and pool", 40, "Completed", 100, -30, -24),
		],
		"reports": [(-24, 100, "All eight villas finished. Pool filled and tested. Snag lists open on two villas.")],
	},
}

TEMPLATES = {
	# basis: a month number, or the place of a stage in the project's list
	"nelum_stages": ("nelum", "Nelum Court: pay as it is built", [
		("Booking", 10, None), ("Foundation finished", 20, 0), ("Structure finished", 25, 1),
		("Brickwork finished", 20, 2), ("Services in", 15, 3), ("On handover", 10, 5),
	]),
	"nelum_monthly": ("nelum", "Nelum Court: twelve months", [
		(f"Month {n}", share, None) for n, share in enumerate([12, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8], start=1)
	]),
	"sandalwood_thirds": ("sandalwood", "Sandalwood Rise: three payments", [
		# three equal parts do not divide evenly: the last takes the cents
		("First third", 33.33, None), ("Second third", 33.33, None), ("Last third", 33.34, None),
	]),
	"thambili_short": ("thambili", "Thambili Bay: 40, 40, 20", [
		("On signing", 40, None), ("Second month", 40, None), ("Third month", 20, None),
	]),
}

AGENTS = [
	# key, name, type, company, project, reports to, commission, joined
	("anusha", "Anusha Kodikara", "Internal Executive", 0, "nelum", None, [("Standard", "Every sale", 1.0), ("Top performer", "From the sixth sale in a month", 1.5)], -900),
	("dinesh", "Dinesh Paranavithana", "Internal Executive", 0, "nelum", "anusha", [("Standard", "Every sale", 0.75)], -400),
	("yasmin", "Yasmin Thahir", "Broker", 1, "sandalwood", None, [("Broker", "Every sale", 2.0)], -260),
	("lakshan", "Lakshan Hettigoda", "Channel Partner", 2, "thambili", None, [("Partner", "Every sale", 2.5)], -350),
]

TARGETS = [("anusha", -120, 60, 5, 250_000_000), ("dinesh", -120, 60, 3, 150_000_000), ("lakshan", -320, 30, 4, 380_000_000)]

LEADS = [
	# first, last, project, status, interest, converted
	("Tharindu", "Abeygoonawardena", "nelum", "Open", "Three bedroom, high floor", False),
	("Selvarani", "Kandasamy", "nelum", "Replied", "Two bedroom, lake view", False),
	("Mohamed Azhar", "Nizamdeen", "nelum", "Interested", "Penthouse", False),
	("Chamodi", "Wijekulasuriya", "sandalwood", "Open", "One bedroom to rent out", False),
	("Prasad", "Udawatta", "sandalwood", "Do Not Contact", "", False),
	("Fathima Rizna", "Cassim", "sandalwood", "Interested", "Two bedroom", False),
	("Jeyanthi", "Sivasubramaniam", "thambili", "Lead", "Beach villa, December visit", False),
	("Ruwanthi", "Dissanayaka", "nelum", "Lead", "Two bedroom", True),
	("Kelum", "Samaratunge", "sandalwood", "Lead", "Two bedroom", True),
	("Nadeesha", "Pathiraja", "thambili", "Lead", "Garden villa", True),
]

CUSTOMERS = [
	"Asanka Weerawardena", "Menaka Jayatilleke", "Farook Marikkar", "Dilrukshi Amaratunga", "Suresh Kanagaratnam",
	"Heshan Madawala", "Ishani Ratwatte-Silva", "Rohan Dahanayaka", "Vasuki Ramanathan", "Buddhika Nawaratna",
]

VISITS = [
	# lead, home, day, agent, status, feedback
	(0, "NC-0301", 2, "anusha", "Scheduled", ""),
	(1, "NC-0201", -6, "dinesh", "Completed", "Liked the view. Will come back with family on Sunday."),
	(2, "NC-0601", -3, "anusha", "Completed", "Wants the terrace plan and the parking layout before deciding."),
	(3, "SR-0101", 5, "yasmin", "Scheduled", ""),
	(5, "SR-0203", -9, "yasmin", "No Show", "Did not come; call again next week."),
	(6, "TB-08", 9, "lakshan", "Scheduled", ""),
	(7, "NC-0102", -75, "dinesh", "Completed", "Decided on the spot. Quotation to follow."),
	(8, "SR-0102", -55, "yasmin", "Completed", "Happy with the price; asked about parking."),
	(9, "TB-04", -140, "lakshan", "Completed", "Chose the garden side."),
	(4, "SR-0104", -20, "yasmin", "Cancelled", "Asked not to be contacted again."),
]

# One line for each home someone has asked about. `how` is how far it went:
#   quoted, discount asked, discount refused, quote lapsed, reserved, expired, cancelled,
#   draft (agreement not signed yet), signed, signed then cancelled
# `paid` lists (instalment, share of it paid, day), oldest first.
DEALS = [
	# home, customer, agent, how, discount %, signed or reserved on, plan, paid
	("NC-0302", "Asanka Weerawardena", "anusha", "signed", 3, -205, "nelum_stages", [(1, 1, -205), (2, 1, -190), (3, 1, -20)]),
	("NC-0304", "Asanka Weerawardena", "anusha", "signed", 0, -160, "nelum_monthly", [(1, 1, -160), (2, 1, -128), (3, 1, -99), (4, 1, -70), (5, 1, -40), (6, 1, -9)]),
	("NC-0202", "Menaka Jayatilleke", "dinesh", "signed", 0, -150, "nelum_monthly", [(1, 1, -150), (2, 1, -119), (3, 0.5, -80)]),
	("NC-0102", "Ruwanthi Dissanayaka", "dinesh", "signed", 2, -70, "nelum_stages", [(1, 1, -68)]),
	("NC-0404", "Farook Marikkar", "anusha", "signed", 0, -45, "nelum_monthly", [(1, 0.4, -44), (1, 0.6, -38), (2, 1, -12)]),
	("SR-0102", "Kelum Samaratunge", "yasmin", "signed", 4, -50, "sandalwood_thirds", [(1, 1, -50), (2, 0.25, -15)]),
	("SR-0301", "Dilrukshi Amaratunga", "yasmin", "signed", 0, -25, "sandalwood_thirds", []),
	("SR-0402", "Suresh Kanagaratnam", None, "signed", 0, -14, None, []),
	("TB-01", "Heshan Madawala", "lakshan", "signed", 0, -160, "thambili_short", [(1, 1, -160), (2, 1, -130), (3, 1, -98)]),
	("TB-04", "Nadeesha Pathiraja", "lakshan", "signed", 2.5, -120, "thambili_short", [(1, 1, -118), (2, 1, -88), (3, 1, -57)]),
	("TB-02", "Ishani Ratwatte-Silva", "lakshan", "signed", 0, -95, "thambili_short", [(1, 1, -95), (2, 0.8, -50)]),
	("SR-0204", "Rohan Dahanayaka", "yasmin", "signed then cancelled", 0, -65, "sandalwood_thirds", []),
	("NC-0401", "Vasuki Ramanathan", "dinesh", "draft", 0, -4, None, []),
	("NC-0503", "Buddhika Nawaratna", "anusha", "reserved", 2, -6, None, []),
	("SR-0502", "Vasuki Ramanathan", "yasmin", "reserved", 0, -2, None, []),
	("TB-07", "Rohan Dahanayaka", "lakshan", "reserved", 0, -9, None, []),
	("NC-0201", "Buddhika Nawaratna", "dinesh", "expired", 0, -45, None, []),
	("SR-0203", "Farook Marikkar", None, "cancelled", 0, -30, None, []),
	("NC-0601", "Asanka Weerawardena", "anusha", "discount asked", 6, -3, None, []),
	("SR-0404", "Menaka Jayatilleke", "yasmin", "discount refused", 9, -12, None, []),
	("TB-08", "Suresh Kanagaratnam", "lakshan", "quoted", 0, -5, None, []),
	("NC-0103", "Dilrukshi Amaratunga", "dinesh", "quote lapsed", 0, -60, None, []),
]

HANDOVERS = [
	# home, status, scheduled, inspected, handed over, keys, defects (what, how bad, state)
	("TB-01", "Handed Over", -22, -20, -15, 1, [("Paint scratch on the front door", "Minor", "Rectified")]),
	("TB-04", "Defects Pending", -12, -10, None, 0, [
		("Kitchen tap drips", "Minor", "Open"), ("Crack in the terrace tile", "Major", "Open"),
		("Bathroom door does not close", "Minor", "Rectified"),
	]),
	("TB-02", "Scheduled", 12, None, None, 0, []),
]

ISSUES = [
	# home, subject, status, detail, day
	("TB-01", "Air conditioner in the second bedroom is noisy", "Open", "It hums at night. Please send the technician.", -4),
	("TB-01", "Extra gate remote", "Closed", "Asked for one more remote for the gate.", -12),
	("TB-04", "When will the terrace tile be replaced?", "Replied", "The owner is coming down next weekend and would like it done before then.", -6),
	("NC-0302", "Change of address for letters", "Resolved", "Please send letters to the Dehiwala address from now on.", -33),
	("NC-0202", "Asks to pay two instalments together", "On Hold", "Waiting for the bank loan. Will pay months 3 and 4 together.", -8),
	("SR-0102", "Parking space number", "Open", "Which space goes with the apartment?", -2),
]

SUPPLIERS = [
	# name, contractor, trade, licence
	("Galwala Ready Mix (Sample)", 0, "", ""),
	("Thisara Steel Traders (Sample)", 0, "", ""),
	("Weligama Tiles and Sanitary (Sample)", 0, "", ""),
	("Nipuna Piling Contractors (Sample)", 1, "Civil", "CIDA-SAMPLE-C2"),
	("Saviru Electrical and Lifts (Sample)", 1, "Electrical", "CIDA-SAMPLE-EM2"),
]

ITEMS = [
	# code, name, group, unit, LKR
	("SMP-CEMENT", "Portland cement, 50 kg bag", "Raw Material", "Nos", 2_150),
	("SMP-STEEL-12", "Reinforcing steel 12 mm, bar", "Raw Material", "Nos", 2_480),
	("SMP-BLOCK-6", "Cement block, 6 inch", "Raw Material", "Nos", 118),
	("SMP-TILE-60", "Porcelain tile 60 x 60 cm, box", "Raw Material", "Box", 5_900),
	("SMP-PAINT-20", "Emulsion paint, 20 litre", "Consumable", "Nos", 18_750),
	("SMP-WC", "Toilet suite, close coupled", "Products", "Set", 46_500),
	("SMP-CABLE", "Copper cable 2.5 sq mm, 100 m roll", "Raw Material", "Nos", 24_300),
]

ORDERS = [
	# project, supplier, ordered, wanted by, state (draft, sent, part, full), lines (item, quantity)
	("nelum", 0, -75, -68, "full", [("SMP-CEMENT", 1_200), ("SMP-BLOCK-6", 9_000)]),
	("nelum", 1, -60, -50, "full", [("SMP-STEEL-12", 850)]),
	("nelum", 2, -18, 6, "part", [("SMP-TILE-60", 640), ("SMP-WC", 48)]),
	("nelum", 4, -9, 14, "sent", [("SMP-CABLE", 160)]),
	("sandalwood", 0, -22, -15, "part", [("SMP-CEMENT", 800)]),
	("sandalwood", 1, -2, 12, "draft", [("SMP-STEEL-12", 420)]),
	("thambili", 2, -80, -70, "full", [("SMP-TILE-60", 380), ("SMP-PAINT-20", 60)]),
]

USED_ON_SITE = [
	("nelum", -30, [("SMP-CEMENT", 930), ("SMP-BLOCK-6", 6_400), ("SMP-STEEL-12", 700)]),
	("sandalwood", -6, [("SMP-CEMENT", 210)]),
	("thambili", -40, [("SMP-TILE-60", 372), ("SMP-PAINT-20", 58)]),
]

BOQS = [
	("nelum", True, [
		("Concrete", "Grade 30 concrete in slabs and beams", "Cubic Meter", 1_850, 46_500),
		("Reinforcement", "High-yield steel, cut, bent and fixed", "Kg", 210_000, 435),
		("Masonry", "6 inch block walls in 1:5 mortar", "Square Meter", 7_400, 5_250),
		("Finishes", "Porcelain floor tiles on screed", "Square Meter", 3_900, 9_800),
		("Services", "Passenger lift, 8 persons, 7 stops", "Nos", 2, 21_500_000),
	]),
	("sandalwood", False, [
		("Earthwork", "Cut to level and cart away", "Cubic Meter", 3_200, 2_650),
		("Concrete", "Grade 25 concrete in foundations", "Cubic Meter", 640, 43_800),
		("Masonry", "Rubble retaining wall", "Cubic Meter", 480, 28_400),
	]),
	("thambili", True, [
		("Roofing", "Clay tiles on timber frame", "Square Meter", 2_150, 12_900),
		("External", "Swimming pool with filter plant", "Nos", 1, 24_800_000),
	]),
]

CONTRACTS = [
	# party kind, party, project, starts, ends, signed by (or None), day signed, terms
	("Supplier", 3, "nelum", -290, 60, "K. Nipuna", -292, "Bored piling for the tower, 48 piles, with load tests on two. Payment on measured work, 5% kept back for a year."),
	("Supplier", 4, "nelum", -60, 200, "S. Saviru", -61, "Supply and fitting of two lifts and the electrical installation, floor by floor."),
	("Supplier", 0, "sandalwood", -20, 300, None, None, "Ready-mixed concrete at agreed rates for the whole of the structure."),
	("Customer", "Heshan Madawala", "thambili", -15, 350, "H. Madawala", -15, "Care of the garden and pool for the first year after handover."),
	("Supplier", 2, "thambili", -300, -30, "T. Weligama", -301, "Tiles and sanitary ware for eight villas. Finished."),
]

EMPLOYEES = [
	# first, last, gender, company, department, job, born, joined
	("Samanthi", "Gunasinghe", "Female", 0, "Sales & Marketing", "Head of Sales", "1983-04-12", -1900),
	("Roshan", "Edirisuriya", "Male", 0, "Construction", "Project Manager", "1979-11-02", -1500),
	("Piumi", "Rathnasekara", "Female", 0, "Finance & Accounts", "Accountant", "1991-07-23", -640),
	("Kavindu", "Halpewatte", "Male", 0, "Engineering & Quantity Surveying", "Quantity Surveyor", "1994-01-30", -380),
	("Ganesh", "Balachandran", "Male", 1, "Construction", "Site Engineer", "1990-09-15", -720),
	("Tharushi", "Bandaranayaka-Gomis", "Female", 1, "Sales & Marketing", "Sales Executive", "1997-03-08", -210),
	("Imran", "Hameedeen", "Male", 2, "Procurement & Supply Chain", "Procurement Officer", "1988-12-19", -980),
	("Sanduni", "Kariyapperuma", "Female", 2, "CRM & Customer Service", "Customer Care Executive", "1995-05-27", -300),
	("Upul", "Mannapperuma", "Male", 3, "Land & Project Development", "Land Officer", "1976-08-04", -2300),
	("Nirosha", "Velayutham", "Female", 4, "Human Resources", "HR Officer", "1987-02-14", -1100),
	("Janaka", "Liyanagama", "Male", 3, "Construction", "Site Engineer", "1985-10-10", -1700),
]
LEFT = ("Janaka", -45)  # no longer works here, since that day
