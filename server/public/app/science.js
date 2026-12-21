/* The science reference (0.30.0): key words, units and formulae, and something useful about every element. Written for
   CamJr in plain words for lower secondary science. Plain data, so it works with no internet. */
"use strict";
const Science = (() => {
  const rows = (text) => text.trim().split("\n").map((line) => line.split("|").map((x) => x.trim()));

  const WORDS = [];
  const topic = (name, text) => rows(text).forEach(([word, meaning]) => WORDS.push([word, meaning, name]));

  topic("Working scientifically", `
Variable|Something that can change in an investigation.
Independent variable|The one thing you choose to change.
Dependent variable|The thing you measure to see the effect.
Control variable|Something kept the same so the test is fair.
Fair test|Only one variable is changed, so it is clear what caused the result.
Hypothesis|An idea that can be tested, with a scientific reason.
Prediction|What you think will happen, said before you test.
Evidence|Observations or measurements that support or go against an idea.
Observation|Something you notice using your senses or an instrument.
Conclusion|What the results show, linked back to the question.
Accurate|Close to the true value.
Precise|Repeated readings are close to each other.
Reliable|You get similar results when you repeat it.
Repeatable|The same person gets similar results again.
Reproducible|A different person or method gets similar results.
Range|The smallest to the largest value used or measured.
Mean|The total of the readings divided by how many there are.
Anomaly|A result that does not fit the pattern.
Trend|The general pattern in the results.
Correlation|Two things change together. It does not prove one causes the other.
Directly proportional|Doubling one doubles the other; the graph is a straight line through zero.
Line of best fit|A line or smooth curve that follows the pattern of the points.
Hazard|Something that could cause harm.
Risk|How likely a hazard is to cause harm, and how bad it would be.
Model|A simpler picture of something, used to explain or predict.
Peer review|Other scientists check work before it is published.
`);
  topic("Cells and living things", `
Cell|The smallest unit of a living thing.
Cell membrane|Controls what goes into and out of a cell.
Cytoplasm|Jelly where most chemical reactions of the cell happen.
Nucleus|In a cell: holds DNA and controls the cell. In an atom: the centre, with protons and neutrons.
Mitochondria|Where aerobic respiration releases energy.
Chloroplast|Part of a plant cell where photosynthesis happens.
Chlorophyll|The green substance that absorbs light for photosynthesis.
Cell wall|Strong outer layer of cellulose that supports a plant cell.
Vacuole|Space filled with sap that helps keep a plant cell firm.
Ribosome|Where proteins are made.
Tissue|A group of similar cells doing one job.
Organ|Different tissues working together, such as the heart or a leaf.
Organ system|Organs working together, such as the digestive system.
Organism|A living thing.
Unicellular|Made of one cell only.
Multicellular|Made of many cells.
Microorganism|A living thing too small to see without a microscope.
Bacteria|Single cells with no nucleus.
Virus|A tiny particle that can only copy itself inside a living cell.
Fungus|A living thing such as yeast or mould that feeds by absorbing food.
Species|Living things that can breed together and have fertile young.
Classification|Sorting living things into groups by their features.
Vertebrate|An animal with a backbone.
Invertebrate|An animal without a backbone.
Adaptation|A feature that helps a living thing survive where it lives.
`);
  topic("Body and health", `
Digestion|Breaking large food molecules into small ones that can be absorbed.
Enzyme|A protein that speeds up a reaction without being used up.
Carbohydrate|Food that gives energy, such as starch and sugar.
Protein|Food used for growth and repair.
Lipid|Fat or oil: stores energy and insulates.
Vitamin|Needed in small amounts to stay healthy.
Mineral|A substance such as calcium or iron needed by the body or a plant.
Fibre|Helps food move through the gut.
Balanced diet|The right amounts of all the food groups.
Small intestine|Where most digested food is absorbed into the blood.
Villi|Tiny finger-like parts that give a large area for absorption.
Respiration|Releasing energy from glucose in cells. It is not the same as breathing.
Aerobic respiration|Glucose + oxygen gives carbon dioxide + water, releasing energy.
Anaerobic respiration|Releasing energy without oxygen; in muscles it makes lactic acid.
Breathing|Moving air into and out of the lungs.
Alveoli|Tiny air sacs where oxygen and carbon dioxide are exchanged.
Diaphragm|Muscle under the lungs that helps you breathe.
Heart|A muscular pump that moves blood round the body.
Artery|Carries blood away from the heart.
Vein|Carries blood back to the heart.
Capillary|Very thin vessel where substances pass between blood and cells.
Red blood cell|Carries oxygen using haemoglobin.
White blood cell|Defends the body against disease.
Platelet|Helps blood to clot.
Plasma|The liquid part of blood.
Skeleton|Bones that support, protect and allow movement.
Joint|Where bones meet.
Antagonistic muscles|A pair of muscles that pull in opposite directions.
Neurone|A nerve cell that carries electrical signals.
Reflex|A fast, automatic response.
Hormone|A chemical messenger carried in the blood.
Pathogen|A microorganism that causes disease.
Immunity|The body's ability to fight a disease it has met before.
Vaccine|A safe form of a pathogen that trains the immune system.
Antibiotic|A medicine that kills bacteria; it does not work on viruses.
Antibody|A protein made by white blood cells to attack a particular pathogen.
Drug|A substance that changes how the body works.
Puberty|The changes that make a child's body able to reproduce.
Menstrual cycle|The monthly cycle of changes in the female reproductive system.
Fertilisation|A male and a female sex cell join.
Gamete|A sex cell, such as a sperm or an egg.
Zygote|The first cell after fertilisation.
Embryo|The early stage of development after the zygote divides.
Placenta|Passes food and oxygen from mother to fetus and removes waste.
`);
  topic("Plants, ecology and inheritance", `
Photosynthesis|Plants make glucose from carbon dioxide and water using light, and give out oxygen.
Stomata|Tiny holes in a leaf that let gases in and out.
Xylem|Tubes that carry water and minerals up a plant.
Phloem|Tubes that carry sugar round a plant.
Transpiration|Water evaporating from leaves, which pulls more water up.
Root hair cell|A root cell with a large surface area to absorb water and minerals.
Pollination|Pollen moves from an anther to a stigma.
Germination|A seed starting to grow.
Seed dispersal|Seeds being carried away from the parent plant.
Ecosystem|Living things and their surroundings, acting together.
Habitat|The place where a living thing lives.
Population|All of one species living in an area.
Community|All the populations living in an area.
Producer|Makes its own food, usually by photosynthesis.
Consumer|Gets food by eating other living things.
Predator|An animal that hunts others.
Prey|An animal that is hunted.
Decomposer|Breaks down dead material and returns nutrients to the soil.
Food chain|Shows how energy passes from one living thing to the next.
Food web|Many food chains joined together.
Competition|Living things needing the same limited resource.
Biodiversity|The variety of living things in an area.
Invasive species|A newcomer that spreads and harms the ecosystem.
Bioaccumulation|A poison building up along a food chain.
Extinction|A species dies out completely.
Variation|Differences between living things of the same kind.
DNA|The molecule that carries genetic instructions.
Gene|A section of DNA that controls a feature.
Chromosome|A long piece of DNA carrying many genes.
Inheritance|Features passed from parents to offspring.
Natural selection|Those best suited survive and breed more, passing on their genes.
Evolution|Change in a species over many generations.
Selective breeding|People choosing which parents breed, to get wanted features.
`);
  topic("Particles and matter", `
Particle|A very small piece of matter, such as an atom or molecule.
Atom|The smallest part of an element that is still that element.
Molecule|Two or more atoms joined together.
Element|A substance made of one kind of atom.
Compound|Two or more elements chemically joined.
Mixture|Substances together but not chemically joined.
Pure substance|Made of only one element or compound.
Impure|Has other substances mixed in.
Proton|Positive particle in the nucleus.
Neutron|Particle with no charge in the nucleus.
Electron|Negative particle moving round the nucleus.
Atomic number|The number of protons in an atom.
Mass number|Protons plus neutrons.
Isotope|Atoms of one element with different numbers of neutrons.
Shell|A level in which electrons move round the nucleus.
Ion|An atom or group that has gained or lost electrons, so it is charged.
Ionic bond|Attraction between positive and negative ions.
Covalent bond|Two atoms sharing a pair of electrons.
Periodic table|Elements arranged in order of atomic number.
Group|A column of the periodic table; its elements behave alike.
Period|A row of the periodic table.
Solid|Fixed shape; particles close and vibrating in place.
Liquid|Takes the shape of its container; particles close but moving past each other.
Gas|Spreads to fill its container; particles far apart and fast.
Melting|Solid changing to liquid.
Freezing|Liquid changing to solid.
Evaporation|Liquid changing to gas at the surface.
Boiling|Liquid changing to gas throughout, at the boiling point.
Condensation|Gas changing to liquid.
Sublimation|Solid changing straight to gas.
Melting point|The temperature at which a solid melts.
Boiling point|The temperature at which a liquid boils.
Diffusion|Particles spreading from a higher to a lower concentration.
Density|Mass in each unit of volume.
Expansion|Getting bigger, usually because it is heated.
`);
  topic("Solutions and separating", `
Solute|The substance that dissolves.
Solvent|The liquid that does the dissolving.
Solution|A solute dissolved in a solvent.
Soluble|Able to dissolve.
Insoluble|Not able to dissolve.
Saturated|No more solute will dissolve at that temperature.
Solubility|How much solute will dissolve.
Concentration|How much solute is in a certain volume of solution.
Dilute|With little solute for the volume.
Filtration|Separating an insoluble solid from a liquid.
Filtrate|The liquid that passes through the filter.
Residue|The solid left in the filter.
Crystallisation|Getting a dissolved solid back as crystals.
Distillation|Boiling a liquid and condensing it again to separate it.
Chromatography|Separating dissolved substances as they travel up paper at different speeds.
Alloy|A mixture of a metal with other elements, such as steel.
`);
  topic("Chemical reactions", `
Chemical reaction|A change that makes new substances.
Physical change|A change with no new substance, such as melting.
Reactant|A substance at the start of a reaction.
Product|A substance made by a reaction.
Word equation|Names of reactants and products, with an arrow.
Formula|Symbols showing which atoms and how many.
Conservation of mass|The total mass stays the same in a reaction.
Combustion|Burning: reacting with oxygen and giving out heat.
Oxidation|Gaining oxygen.
Reduction|Losing oxygen.
Thermal decomposition|Heating breaks one substance into simpler ones.
Displacement|A more reactive element takes the place of a less reactive one.
Reactivity series|Metals listed from most to least reactive.
Corrosion|A metal being slowly damaged by reacting with its surroundings.
Rusting|Iron reacting with water and oxygen.
Exothermic|Gives out energy, so the surroundings warm up.
Endothermic|Takes in energy, so the surroundings cool down.
Rate of reaction|How fast reactants turn into products.
Catalyst|Speeds up a reaction without being used up.
Collision|Particles must hit each other hard enough to react.
Acid|Has a pH below 7.
Alkali|A base that dissolves in water; pH above 7.
Base|A substance that neutralises an acid.
Neutral|pH 7.
Neutralisation|Acid + base gives a salt and water.
Indicator|Changes colour to show whether something is acidic or alkaline.
pH scale|0 to 14: how acidic or alkaline a solution is.
Salt|A compound made when a metal takes the place of hydrogen in an acid.
Electrolysis|Using electricity to split a compound.
Hydrocarbon|A compound of hydrogen and carbon only.
Polymer|A very long molecule made of many small ones joined.
`);
  topic("Forces and motion", `
Force|A push or pull, measured in newtons (N).
Contact force|Acts only when objects touch.
Non-contact force|Acts at a distance, such as gravity or magnetism.
Mass|How much matter there is, in kilograms. It is the same everywhere.
Weight|The force of gravity on a mass, in newtons.
Gravity|The attraction between masses.
Gravitational field strength|Force on each kilogram; about 10 N/kg on Earth.
Friction|A force that opposes sliding.
Air resistance|Friction from the air, opposing motion.
Drag|The resisting force from a liquid or gas.
Upthrust|The upward force from a liquid or gas.
Tension|The pulling force in a stretched string or wire.
Normal force|The push of a surface, at right angles to it.
Resultant force|The single force with the same effect as all the forces together.
Balanced forces|Resultant is zero: no change in speed or direction.
Unbalanced forces|Speed or direction changes.
Speed|Distance travelled in each unit of time.
Velocity|Speed in a stated direction.
Acceleration|How quickly velocity changes.
Terminal velocity|The steady speed when drag balances weight.
Pressure|Force on each unit of area.
Moment|The turning effect of a force.
Pivot|The point something turns about.
Lever|A bar turning about a pivot to move a load.
Equilibrium|Forces and moments are balanced.
Extension|The increase in length when stretched.
Elastic|Returns to its shape when the force is removed.
`);
  topic("Energy", `
Energy|What is needed to make things happen, measured in joules (J).
Kinetic energy|Energy of a moving object.
Gravitational potential energy|Energy stored by being raised up.
Elastic energy|Energy stored by stretching or squashing.
Chemical energy|Energy stored in food, fuel and cells.
Thermal energy|Energy stored in the moving particles of a substance.
Conservation of energy|Energy is not made or destroyed, only transferred.
Transfer|Energy moving from one place or store to another.
Dissipated|Spread out into the surroundings and less useful.
Efficiency|The fraction of the energy that does the useful job.
Work done|Energy transferred when a force moves something.
Power|Energy transferred each second, in watts (W).
Temperature|How hot something is, in °C.
Heat|Energy moving from a hotter place to a cooler one.
Conduction|Heat passing through a material from particle to particle.
Convection|Heat carried by a moving liquid or gas.
Radiation|Energy carried as waves; it needs no material.
Insulator|Does not let heat or electricity pass easily.
Conductor|Lets heat or electricity pass easily.
Renewable|A resource that is replaced as it is used, such as wind.
Non-renewable|A resource that will run out, such as coal.
Fossil fuel|Coal, oil or gas formed from ancient living things.
`);
  topic("Waves, light and sound", `
Wave|A way of moving energy without moving matter along with it.
Amplitude|The greatest height of a wave from its middle.
Wavelength|The length of one complete wave.
Frequency|Waves each second, in hertz (Hz).
Pitch|How high or low a sound is; set by frequency.
Loudness|Set by the amplitude of the sound wave.
Vibration|Moving to and fro.
Vacuum|A space with no particles. Sound cannot cross it.
Echo|Sound reflected back.
Ultrasound|Sound too high for people to hear.
Reflection|Light or sound bouncing off a surface.
Refraction|Bending as a wave changes speed in a new material.
Normal|A line at right angles to a surface where a ray meets it.
Angle of incidence|Angle between the incoming ray and the normal.
Angle of reflection|Angle between the reflected ray and the normal; equal to the angle of incidence.
Dispersion|White light splitting into colours.
Spectrum|The spread of colours or of wave types.
Absorb|Take in.
Transmit|Let through.
Opaque|Lets no light through.
Transparent|Lets light through clearly.
Translucent|Lets light through but not a clear image.
Lens|Curved glass that bends light to a focus.
`);
  topic("Electricity and magnetism", `
Current|The flow of charge, measured in amperes (A).
Charge|A property of particles, positive or negative, measured in coulombs (C).
Voltage|The energy given to or by each unit of charge, in volts (V).
Potential difference|Another name for voltage across a component.
Resistance|How much a component opposes current, in ohms (Ω). More resistance means less current for the same voltage.
Resistor|A component that adds resistance.
Variable resistor|A resistor that can be adjusted to change the current.
Circuit|A complete path for current.
Series circuit|One path only; the current is the same everywhere.
Parallel circuit|Two or more branches; the current splits between them.
Ammeter|Measures current; connected in series.
Voltmeter|Measures voltage; connected in parallel.
Cell (electrical)|A single source of voltage.
Battery|Two or more cells joined.
Switch|Opens or closes a circuit.
Lamp|Gives out light when current passes.
Fuse|A thin wire that melts and breaks the circuit if the current is too big.
Diode|Lets current flow one way only.
Short circuit|A path with very little resistance, giving a large current.
Static electricity|Charge that builds up on an insulator.
Magnet|Has a north and a south pole and attracts magnetic materials.
Magnetic material|Iron, steel, nickel or cobalt.
Magnetic field|The region where a magnetic force acts.
Electromagnet|A magnet made by current in a coil; it can be switched off.
`);
  topic("Earth and space", `
Crust|The thin solid outer layer of the Earth.
Mantle|The thick layer under the crust; solid but able to flow slowly.
Core|The centre of the Earth: liquid outer part and solid inner part.
Igneous rock|Rock formed from cooled magma or lava.
Sedimentary rock|Rock formed from layers pressed together.
Metamorphic rock|Rock changed by heat and pressure.
Magma|Melted rock underground.
Lava|Melted rock at the surface.
Weathering|Rock being broken down where it is.
Erosion|Broken rock being carried away.
Fossil|Remains or traces of ancient life preserved in rock.
Rock cycle|How the three kinds of rock change into each other.
Tectonic plate|A large moving piece of the Earth's outer shell.
Earthquake|Shaking when stress between plates is suddenly released.
Volcano|An opening where magma reaches the surface.
Atmosphere|The layer of gases round the Earth.
Greenhouse effect|Gases trap some of the heat leaving the Earth.
Climate|The usual weather over many years.
Weather|Conditions at a particular time.
Climate change|A long-term shift in climate.
Water cycle|Water evaporates, condenses, falls and flows back.
Carbon cycle|How carbon moves between air, living things, sea and rocks.
Orbit|The path of one object round another.
Planet|A large body orbiting a star.
Moon|A natural object orbiting a planet.
Star|A huge ball of gas giving out light.
Galaxy|A very large group of stars.
Solar System|The Sun and everything orbiting it.
Light year|The distance light travels in a year.
Asteroid|A rocky object orbiting the Sun.
Comet|An icy object that grows a tail near the Sun.
Eclipse|One body blocking light from reaching another.
Season|Caused by the tilt of the Earth's axis as it orbits the Sun.
`);

  /* quantity, symbol, unit */
  const UNITS = rows(`
Length, distance|l, d, s|metre (m); also mm, cm, km
Area|A|square metre (m²); also cm²
Volume|V|cubic metre (m³); also cm³, litre (l), ml
Mass|m|kilogram (kg); also g, mg
Time|t|second (s); also min, h
Temperature|T|degree Celsius (°C); kelvin (K)
Speed, velocity|v|metre per second (m/s); also km/h
Acceleration|a|metre per second squared (m/s²)
Force, weight|F, W|newton (N)
Gravitational field strength|g|newton per kilogram (N/kg)
Density|ρ|kg/m³ or g/cm³
Pressure|p|pascal (Pa), the same as N/m²; also N/cm²
Moment|M|newton metre (N m)
Energy, work|E, W|joule (J); also kJ
Power|P|watt (W), the same as J/s; also kW
Charge|Q|coulomb (C)
Current|I|ampere (A); also mA
Voltage|V|volt (V)
Resistance|R|ohm (Ω)
Frequency|f|hertz (Hz); also kHz
Wavelength|λ|metre (m)
Concentration|c|g/dm³
`);
  /* group, formula in words, the same in symbols, how to use it */
  const FORMULAE = rows(`
Motion|speed = distance ÷ time|v = d ÷ t|100 m in 20 s is 5 m/s.
Motion|distance = speed × time|d = v × t|5 m/s for 12 s is 60 m.
Motion|time = distance ÷ speed|t = d ÷ v|60 m at 5 m/s takes 12 s.
Motion|acceleration = change in velocity ÷ time|a = (v − u) ÷ t|0 to 10 m/s in 5 s is 2 m/s².
Forces|weight = mass × gravitational field strength|W = m × g|A 3 kg bag weighs 3 × 10 = 30 N.
Forces|force = mass × acceleration|F = m × a|2 kg at 3 m/s² needs 6 N.
Forces|pressure = force ÷ area|p = F ÷ A|60 N on 3 m² is 20 Pa.
Forces|moment = force × distance from pivot|M = F × d|10 N at 0.5 m is 5 N m.
Forces|balanced lever: clockwise moments = anticlockwise moments|F₁ × d₁ = F₂ × d₂|4 N at 3 m balances 6 N at 2 m.
Matter|density = mass ÷ volume|ρ = m ÷ V|54 g in 20 cm³ is 2.7 g/cm³.
Matter|mass = density × volume|m = ρ × V|2.7 g/cm³ × 10 cm³ is 27 g.
Energy|work done = force × distance moved|W = F × d|20 N moved 4 m is 80 J.
Energy|power = energy ÷ time|P = E ÷ t|600 J in 30 s is 20 W.
Energy|efficiency = useful energy out ÷ total energy in × 100|%|30 J useful from 120 J is 25%.
Energy|gravitational potential energy = mass × g × height|E = m × g × h|2 kg raised 3 m gains 60 J.
Energy|kinetic energy = ½ × mass × speed²|E = ½mv²|2 kg at 3 m/s has 9 J.
Electricity|voltage = current × resistance|V = I × R|2 A through 6 Ω needs 12 V.
Electricity|current = voltage ÷ resistance|I = V ÷ R|12 V across 4 Ω gives 3 A.
Electricity|resistance = voltage ÷ current|R = V ÷ I|6 V and 0.5 A gives 12 Ω.
Electricity|series resistors add|R = R₁ + R₂|4 Ω and 6 Ω make 10 Ω.
Electricity|electrical power = voltage × current|P = V × I|230 V and 2 A is 460 W.
Electricity|charge = current × time|Q = I × t|2 A for 30 s is 60 C.
Waves|wave speed = frequency × wavelength|v = f × λ|50 Hz and 2 m gives 100 m/s.
Chemistry|concentration = mass of solute ÷ volume of solution|g/dm³|10 g in 2 dm³ is 5 g/dm³.
Chemistry|mass of products = mass of reactants|conservation of mass|4 g + 32 g gives 36 g.
Biology|magnification = size of image ÷ real size|M = I ÷ A|An image 50 mm of a 0.5 mm object is ×100.
Biology|aerobic respiration|glucose + oxygen → carbon dioxide + water|Energy is released.
Biology|photosynthesis|carbon dioxide + water → glucose + oxygen|Needs light and chlorophyll.
Number|mean = total ÷ number of readings||(4 + 5 + 6) ÷ 3 = 5
`);

  /* ---------------------------------------------------------------- the elements, by atomic number:
     relative atomic mass (in brackets: no stable form), then what it is like and what it is used for */
  const ELEMENTS = rows(`
1.0|Lightest gas; burns to make water. Rocket fuel, making ammonia, fuel cells.
4.0|Very light, unreactive gas. Balloons, cooling MRI scanners.
6.9|Soft, light, reactive metal. Rechargeable batteries.
9.0|Light, stiff metal; its dust is harmful. Aircraft parts, X-ray windows.
10.8|Hard metalloid. Heat-resistant glass.
12.0|Basis of life: diamond, graphite, coal. Fuels, pencils, steel making.
14.0|Unreactive gas, 78% of air. Fertilisers, keeping food fresh.
16.0|About 21% of air; needed for respiration and burning.
19.0|Very reactive, poisonous yellow gas. Its compounds protect teeth.
20.2|Unreactive gas that glows red-orange in signs.
23.0|Soft, very reactive metal; fizzes in water. Part of table salt.
24.3|Light metal that burns with a bright white flame. Alloys, fireworks; needed for chlorophyll.
27.0|Light metal with a protective oxide layer. Cans, aircraft, foil.
28.1|Metalloid in sand. Computer chips, glass, solar cells.
31.0|Reactive non-metal. Needed in DNA and bones; fertilisers, matches.
32.1|Yellow non-metal. Making sulfuric acid, hardening rubber.
35.5|Poisonous green gas. Kills germs in water; bleach, PVC.
39.9|Unreactive gas. Filling light bulbs, shielding welding.
39.1|Very reactive metal; burns lilac in water. Fertilisers; needed by nerves.
40.1|Reactive metal. Bones, teeth, limestone, cement.
45.0|Light metal. Strong alloys for sports equipment.
47.9|Strong, light, does not corrode. Aircraft, replacement joints; its oxide is white paint.
50.9|Hard metal. Tough steel for tools.
52.0|Shiny, hard metal. Stainless steel, plating.
54.9|Hard, brittle metal. Strong steel; its oxide is a catalyst.
55.8|Magnetic metal that rusts. Steel for building; in haemoglobin.
58.9|Magnetic metal. Batteries, magnets, blue glass.
58.7|Magnetic, corrosion-resistant metal. Coins, batteries, catalyst for margarine.
63.5|Excellent conductor, unreactive with water. Wires and pipes.
65.4|Metal used to coat iron against rust (galvanising); batteries; needed by the body.
69.7|Metal that melts in your hand. LEDs.
72.6|Metalloid. Electronics, fibre optics.
74.9|Poisonous metalloid. Used in some electronics.
79.0|Non-metal. Solar cells, copiers; a tiny amount is needed by the body.
79.9|Brown liquid non-metal with a choking vapour. Flame retardants.
83.8|Unreactive gas. Some lamps and flashes.
85.5|Very reactive metal. Atomic clocks, research.
87.6|Reactive metal. Red fireworks.
88.9|Metal used in LEDs and lasers.
91.2|Corrosion-resistant metal. Nuclear reactors, ceramics.
92.9|Metal used in strong steels and superconducting magnets.
96.0|Hard metal with a high melting point. Steel alloys.
(97)|First element made artificially. Radioactive; used in medical scans.
101.1|Hard metal. Electrical contacts, catalysts.
102.9|Rare, shiny metal. Car catalytic converters.
106.4|Metal that soaks up hydrogen. Catalytic converters, electronics.
107.9|Best electrical conductor. Jewellery, mirrors, electronics.
112.4|Poisonous metal. Some batteries and pigments.
114.8|Soft metal. Touch screens.
118.7|Soft, unreactive metal. Coating food cans, solder.
121.8|Metalloid. Flame retardants, alloys.
127.6|Metalloid. Solar panels, alloys.
126.9|Dark solid that gives a purple vapour. Antiseptic; needed by the thyroid.
131.3|Unreactive gas. Bright lamps, spacecraft engines.
132.9|Very reactive metal. Atomic clocks.
137.3|Reactive metal. Green fireworks; barium sulfate for gut X-rays.
138.9|Soft metal. Camera lenses, batteries.
140.1|Metal in lighter flints and glass polish.
140.9|Metal used in strong magnets and yellow glass.
144.2|Makes very strong magnets: motors, headphones, wind turbines.
(145)|Radioactive and rare. Some long-life batteries.
150.4|Metal used in heat-resistant magnets.
152.0|Gives red and blue glow in screens and banknote security.
157.3|Used to improve MRI scan pictures.
158.9|Gives green light in screens.
162.5|Helps magnets in electric cars work when hot.
164.9|Very strongly magnetic metal. Lasers.
167.3|Boosts signals in fibre optic cables.
168.9|Rare metal. Portable X-ray sources.
173.0|Soft metal. Lasers, steel.
175.0|Hard rare metal. Catalysts, cancer research.
178.5|Metal used in nuclear control rods and chips.
180.9|Very corrosion-resistant. Capacitors in phones, implants.
183.8|Highest melting point of any metal. Filaments, cutting tools.
186.2|Rare, heat-resistant metal. Jet engines.
190.2|Densest element. Hard alloys, pen tips.
192.2|Very dense, hardly corrodes. Spark plugs.
195.1|Unreactive precious metal. Catalysts, jewellery, cancer drugs.
197.0|Unreactive, never tarnishes. Jewellery, electronics.
200.6|Liquid metal, poisonous. Once used in thermometers.
204.4|Soft, very poisonous metal. Special glass.
207.2|Dense, soft, poisonous. Car batteries, radiation shields.
209.0|Brittle metal. Stomach medicines, low-melting alloys.
(209)|Highly radioactive metal found by Marie Curie's team in uranium ore.
(210)|Very rare, radioactive. Studied for cancer treatment.
(222)|Radioactive gas that can collect in buildings and harm lungs.
(223)|Radioactive and very short-lived. Research only.
(226)|Radioactive metal. Once in glowing paint; now rarely used.
(227)|Radioactive metal that glows. Research.
232.0|Radioactive metal. Possible nuclear fuel.
231.0|Rare radioactive metal. Research.
238.0|Radioactive metal. Fuel for nuclear power stations.
(237)|Radioactive, made in reactors. Research.
(244)|Radioactive. Nuclear fuel and weapons; powers some space probes.
(243)|Radioactive. Used in many smoke alarms.
(247)|Radioactive, made in laboratories. Space instruments.
(247)|Made in laboratories. Used to make heavier elements.
(251)|Made in laboratories. Starts nuclear reactors, checks metals.
`);
  while (ELEMENTS.length < 118) ELEMENTS.push([`(${[252, 257, 258, 259, 266, 267, 268, 269, 270, 269, 278, 281, 282, 285, 286, 289, 290, 293, 294, 294][ELEMENTS.length - 98]})`, "Made a few atoms at a time in laboratories; breaks apart quickly. Used only for research."]);

  const GASES = [1, 2, 7, 8, 9, 10, 17, 18, 36, 54, 86], LIQUIDS = [35, 80];
  const METALLOIDS = [5, 14, 32, 33, 51, 52], NONMETALS = [1, 2, 6, 7, 8, 9, 10, 15, 16, 17, 18, 34, 35, 36, 53, 54, 85, 86];
  function electrons(z) {                          // the simple shell pattern, true for the first twenty
    if (z > 20) return "";
    const out = [];
    for (let left = z, most = [2, 8, 8, 2], i = 0; left > 0; i++) { out.push(Math.min(left, most[i])); left -= most[i]; }
    return out.join(", ");
  }
  const FAMILY = { 1: "Alkali metal (Group 1): one outer electron; reactivity increases down the group.", 2: "Group 2 metal: two outer electrons; reacts less sharply than Group 1.",
    17: "Halogen (Group 7): one electron short of a full shell; reactivity decreases down the group.", 18: "Noble gas (Group 0): full outer shell, so very unreactive." };
  // what the reference shows for one element: [heading, text] pairs
  function about(z, group) {
    const [mass, use] = ELEMENTS[z - 1], known = mass[0] !== "(";
    const kind = METALLOIDS.includes(z) ? "Metalloid" : NONMETALS.includes(z) ? "Non-metal" : z > 103 ? "Expected to be a metal" : "Metal";
    const state = z > 99 ? "" : GASES.includes(z) ? "gas" : LIQUIDS.includes(z) ? "liquid" : "solid";
    const n = Math.round(Number(mass.replace(/[()]/g, ""))) - z;
    const out = [["What it is like and used for", use], ["Type", kind + (state ? `, a ${state} at room temperature` : "")],
      [known ? "Relative atomic mass" : "Mass number of its longest-lived form", mass.replace(/[()]/g, "")],
      ["In one atom", `${z} protons, ${z} electrons, about ${n} neutrons`]];
    if (electrons(z)) out.push(["Electron arrangement", electrons(z)]);
    const family = z === 1 ? "" : z > 100 ? "" : FAMILY[group];
    if (family) out.push(["Family", family]);
    else if (group >= 3 && group <= 12) out.push(["Family", "Transition metal: usually hard and strong, often forms coloured compounds, useful as catalysts."]);
    return out;
  }
  return { WORDS, UNITS, FORMULAE, ELEMENTS, about };
})();
